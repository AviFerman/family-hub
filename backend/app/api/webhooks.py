"""WhatsApp webhook — the only endpoint reachable from the internet (via Cloudflare Tunnel, path-limited).

* GET: Meta's verification handshake (hub.verify_token).
* POST: every request must carry a valid ``X-Hub-Signature-256`` (HMAC-SHA256 of the raw body with the
  app secret). Only quick-reply taps from the owner's own number are acted on; any other inbound
  message is ignored and never stored.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import re

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import PlainTextResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.db import get_session
from app.models.finance import Anomaly, UserSettings
from app.notify.outbox import queue_text

router = APIRouter(prefix="/webhooks", tags=["webhooks"])
PAYLOAD = re.compile(r"^anomaly:(\d+):(ok|suspicious)$")
STATUS = {"ok": "confirmed_ok", "suspicious": "suspicious"}
REPLY = {
    "ok": "✅ תודה, סימנתי שהחיוב תקין.",
    "suspicious": "⚠️ סימנתי את החיוב כחשוד. מומלץ להתקשר עכשיו לחברת האשראי ולחסום את הכרטיס.",
}


def valid_signature(body: bytes, header: str | None) -> bool:
    secret = get_settings().whatsapp_app_secret
    if not secret or not header or not header.startswith("sha256="):
        return False
    expected = hmac.new(secret.get_secret_value().encode(), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, header.removeprefix("sha256="))


@router.get("/whatsapp", response_class=PlainTextResponse)
async def verify(
    mode: str = Query(alias="hub.mode"),
    token: str = Query(alias="hub.verify_token"),
    challenge: str = Query(alias="hub.challenge"),
) -> str:
    expected = get_settings().whatsapp_verify_token
    if mode == "subscribe" and expected and hmac.compare_digest(token, expected.get_secret_value()):
        return challenge
    raise HTTPException(status_code=403)


def _button_payloads(event: dict) -> list[tuple[str, str]]:
    """(from, payload) for every quick-reply / interactive button tap in the event."""
    out = []
    for entry in event.get("entry", []):
        for change in entry.get("changes", []):
            for m in change.get("value", {}).get("messages", []) or []:
                payload = None
                if m.get("type") == "button":
                    payload = m.get("button", {}).get("payload")
                elif m.get("type") == "interactive":
                    payload = m.get("interactive", {}).get("button_reply", {}).get("id")
                if payload:
                    out.append((str(m.get("from", "")), payload))
    return out


@router.post("/whatsapp")
async def receive(request: Request, db: AsyncSession = Depends(get_session)) -> dict:
    body = await request.body()
    if not valid_signature(body, request.headers.get("x-hub-signature-256")):
        raise HTTPException(status_code=401)
    try:
        event = json.loads(body)
    except ValueError as exc:
        raise HTTPException(status_code=400) from exc

    handled = 0
    for sender, payload in _button_payloads(event):
        match = PAYLOAD.match(payload)
        if not match:
            continue
        owner = await db.scalar(select(UserSettings).where(UserSettings.whatsapp_number == sender))
        if owner is None:
            continue
        anomaly = await db.get(Anomaly, int(match.group(1)))
        if anomaly is None or anomaly.user_id != owner.user_id:
            continue
        anomaly.status = STATUS[match.group(2)]
        await queue_text(db, owner.user_id, REPLY[match.group(2)])
        handled += 1
    await db.commit()
    return {"handled": handled}  # always 200 for a signed request, or Meta retries
