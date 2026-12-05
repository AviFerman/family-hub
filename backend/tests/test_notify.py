import hashlib
import hmac
import json
from datetime import UTC, date, datetime, time, timedelta

import httpx
import pytest
from pydantic import SecretStr
from sqlalchemy import select

from app.agents.anomaly import detect
from app.config import get_settings
from app.ingest.base import ParseResult, RawTransaction
from app.ingest.service import ingest
from app.jobs.finance import after_ingest
from app.models.finance import Anomaly, OutboundMessage, UserSettings
from app.notify.outbox import (
    MAX_ATTEMPTS,
    next_allowed,
    queue_anomaly_alerts,
    queue_otp_skip_note,
    send_outbox,
)
from app.notify.whatsapp import WhatsAppClient, WhatsAppError

IL = "Asia/Jerusalem"
NUMBER = "972501234567"


def utc(local: str) -> datetime:
    """'2026-12-05 23:30' in Israel (UTC+2 in December) → aware UTC datetime."""
    return datetime.fromisoformat(local).replace(tzinfo=UTC) - timedelta(hours=2)


@pytest.fixture
def wa(monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "whatsapp_token", SecretStr("tkn"))
    monkeypatch.setattr(s, "whatsapp_phone_number_id", "123")
    monkeypatch.setattr(s, "whatsapp_app_secret", SecretStr("app-secret"))
    monkeypatch.setattr(s, "whatsapp_verify_token", SecretStr("verify-me"))
    sent: list[dict] = []

    def handle(request: httpx.Request) -> httpx.Response:
        sent.append(json.loads(request.content))
        assert request.headers["authorization"] == "Bearer tkn"
        return httpx.Response(200, json={"messages": [{"id": f"wamid.{len(sent)}"}]})

    client = WhatsAppClient(httpx.AsyncClient(transport=httpx.MockTransport(handle)))
    return client, sent


def test_quiet_hours() -> None:
    q = (time(22), time(7))
    assert next_allowed(utc("2026-12-05 23:30"), *q, IL) == utc("2026-12-06 07:00")
    assert next_allowed(utc("2026-12-06 03:00"), *q, IL) == utc("2026-12-06 07:00")
    assert next_allowed(utc("2026-12-06 12:00"), *q, IL) == utc("2026-12-06 12:00")
    assert next_allowed(utc("2026-12-06 14:00"), time(13), time(15), IL) == utc("2026-12-06 15:00")
    assert next_allowed(utc("2026-12-06 14:00"), time(8), time(8), IL) == utc("2026-12-06 14:00")


async def test_client_formats_and_errors(wa, monkeypatch) -> None:
    client, sent = wa
    assert (
        await client.send_template(NUMBER, "anomaly_alert", ["טקסט"], ["a:1:ok", "a:1:suspicious"])
        == "wamid.1"
    )
    t = sent[0]["template"]
    assert t["name"] == "anomaly_alert" and t["language"]["code"] == "he"
    assert t["components"][0]["parameters"][0]["text"] == "טקסט"
    assert t["components"][2] == {
        "type": "button",
        "sub_type": "quick_reply",
        "index": "1",
        "parameters": [{"type": "payload", "payload": "a:1:suspicious"}],
    }
    bad = WhatsAppClient(
        httpx.AsyncClient(
            transport=httpx.MockTransport(lambda r: httpx.Response(400, json={"error": {"code": 131026}}))
        )
    )
    with pytest.raises(WhatsAppError, match="http_400:131026"):
        await bad.send_text(NUMBER, "x")
    monkeypatch.setattr(get_settings(), "whatsapp_token", None)
    with pytest.raises(WhatsAppError):
        WhatsAppClient()


async def big_charge(db, user) -> list[int]:
    rows = [
        RawTransaction("max", "2222", date(2025, 12, 1) + timedelta(days=7 * i), -40000, "שופרסל דיל")
        for i in range(30)
    ]
    await ingest(db, user.id, ParseResult("max", rows))
    stats = await ingest(
        db,
        user.id,
        ParseResult("max", [RawTransaction("max", "2222", date(2026, 12, 4), -160000, "שופרסל דיל")]),
    )
    return stats.new_transaction_ids


async def test_alert_flow_with_quiet_hours(db, user, wa) -> None:
    client, sent = wa
    db.add(UserSettings(user_id=user.id, whatsapp_number=NUMBER))
    ids = await big_charge(db, user)
    await detect(db, user.id, ids)
    assert await queue_anomaly_alerts(db, user.id, now=utc("2026-12-05 23:30")) == 1
    assert await queue_anomaly_alerts(db, user.id, now=utc("2026-12-05 23:31")) == 0  # queued once

    assert await send_outbox(db, client, now=utc("2026-12-06 06:59")) == 0
    assert await send_outbox(db, client, now=utc("2026-12-06 07:00")) == 1
    anomaly = await db.scalar(select(Anomaly).where(Anomaly.kind == "high_amount"))
    buttons = [c["parameters"][0]["payload"] for c in sent[0]["template"]["components"][1:]]
    assert buttons == [f"anomaly:{anomaly.id}:ok", f"anomaly:{anomaly.id}:suspicious"]
    assert sent[0]["to"] == NUMBER
    msg = await db.scalar(select(OutboundMessage))
    assert msg.sent_at is not None and msg.provider_id == "wamid.1"
    assert await send_outbox(db, client, now=utc("2026-12-06 07:01")) == 0


async def test_pipeline_queues_alert(db, user, monkeypatch) -> None:
    monkeypatch.setattr(get_settings(), "anthropic_api_key", None)
    ids = await big_charge(db, user)
    findings = await after_ingest(db, user.id, ids)
    assert [f.kind for f in findings] == ["high_amount"]
    assert (await db.scalar(select(OutboundMessage))).template == "anomaly_alert"


async def test_unconfigured_and_otp_guard(db, user, wa) -> None:
    client, sent = wa
    await queue_otp_skip_note(db, user.id, "isracard", now=utc("2026-12-06 12:00"))
    for _ in range(MAX_ATTEMPTS + 1):
        await send_outbox(db, client, now=utc("2026-12-06 12:00"))
    msg = await db.scalar(select(OutboundMessage))
    assert msg.error == "not_configured" and msg.attempts == MAX_ATTEMPTS and sent == []

    db.add(UserSettings(user_id=user.id, whatsapp_number=NUMBER))
    db.add(
        OutboundMessage(
            user_id=user.id,
            channel="whatsapp",
            template="text",
            payload=json.dumps({"text": "קוד האימות שלך: 482913"}),
            not_before=utc("2026-12-06 12:00"),
            attempts=0,
        )
    )
    await db.flush()
    await send_outbox(db, client, now=utc("2026-12-06 12:00"))
    blocked = await db.scalar(select(OutboundMessage).where(OutboundMessage.template == "text"))
    assert blocked.error == "blocked_otp" and sent == []


def sign(body: bytes, secret: str = "app-secret") -> str:
    return "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()


def tap(sender: str, payload: str) -> bytes:
    msg = {"from": sender, "type": "button", "button": {"payload": payload, "text": "⚠️ חשוד"}}
    return json.dumps({"entry": [{"changes": [{"value": {"messages": [msg]}}]}]}).encode()


async def test_webhook_verify(api, wa) -> None:
    q = {"hub.mode": "subscribe", "hub.verify_token": "verify-me", "hub.challenge": "42"}
    r = await api.get("/webhooks/whatsapp", params=q)
    assert r.status_code == 200 and r.text == "42"
    r = await api.get("/webhooks/whatsapp", params={**q, "hub.verify_token": "nope"})
    assert r.status_code == 403


async def test_webhook_button_tap(api, db, user, wa) -> None:
    db.add(UserSettings(user_id=user.id, whatsapp_number=NUMBER))
    ids = await big_charge(db, user)
    await detect(db, user.id, ids)
    await db.commit()
    anomaly = await db.scalar(select(Anomaly).where(Anomaly.kind == "high_amount"))

    body = tap(NUMBER, f"anomaly:{anomaly.id}:suspicious")
    assert (await api.post("/webhooks/whatsapp", content=body)).status_code == 401
    bad = await api.post(
        "/webhooks/whatsapp", content=body, headers={"x-hub-signature-256": sign(body, "wrong")}
    )
    assert bad.status_code == 401

    stranger = tap("972500000000", f"anomaly:{anomaly.id}:ok")
    r = await api.post(
        "/webhooks/whatsapp", content=stranger, headers={"x-hub-signature-256": sign(stranger)}
    )
    assert r.json() == {"handled": 0}

    r = await api.post("/webhooks/whatsapp", content=body, headers={"x-hub-signature-256": sign(body)})
    assert r.status_code == 200 and r.json() == {"handled": 1}
    await db.refresh(anomaly)
    assert anomaly.status == "suspicious"
    reply = await db.scalar(select(OutboundMessage).where(OutboundMessage.template == "text"))
    assert "חשוד" in json.loads(reply.payload)["text"]

    garbage = b"not json"
    r = await api.post("/webhooks/whatsapp", content=garbage, headers={"x-hub-signature-256": sign(garbage)})
    assert r.status_code == 400
