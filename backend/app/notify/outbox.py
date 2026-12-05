"""Outgoing notification queue. Messages wait in ``outbound_messages`` until quiet hours end, then
``send_outbox`` (every minute) delivers them. Bodies never contain OTPs or health details."""

from __future__ import annotations

import json
import logging
from datetime import UTC, datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.finance.credentials import COMPANY_LABELS
from app.models.finance import Anomaly, OutboundMessage, UserSettings
from app.notify.whatsapp import WhatsAppClient, WhatsAppError
from app.security.otp_filter import is_otp

log = logging.getLogger(__name__)
MAX_ATTEMPTS = 5
QUIET_START, QUIET_END = time(22), time(7)


def next_allowed(now: datetime, quiet_start: time, quiet_end: time, tz: str = "Asia/Jerusalem") -> datetime:
    """``now`` if outside quiet hours, else the end of the quiet window (both in UTC)."""
    local = now.astimezone(ZoneInfo(tz))
    t = local.time()
    if quiet_start == quiet_end:
        return now
    if quiet_start < quiet_end:  # e.g. 13:00–15:00
        quiet = quiet_start <= t < quiet_end
        end_day = local.date()
    else:  # wraps midnight, e.g. 22:00–07:00
        quiet = t >= quiet_start or t < quiet_end
        end_day = local.date() + timedelta(days=1) if t >= quiet_start else local.date()
    if not quiet:
        return now
    end = datetime.combine(end_day, quiet_end, tzinfo=ZoneInfo(tz))
    return end.astimezone(UTC)


async def _queue(
    db: AsyncSession, user_id: int, template: str, payload: dict, now: datetime
) -> OutboundMessage:
    s = await db.get(UserSettings, user_id)
    start, end = (s.quiet_start, s.quiet_end) if s else (QUIET_START, QUIET_END)
    msg = OutboundMessage(
        user_id=user_id,
        channel="whatsapp",
        template=template,
        payload=json.dumps(payload, ensure_ascii=False),
        not_before=next_allowed(now, start, end, get_settings().timezone),
        attempts=0,
    )
    db.add(msg)
    await db.flush()
    return msg


async def queue_anomaly_alerts(db: AsyncSession, user_id: int, now: datetime | None = None) -> int:
    now = now or datetime.now(UTC)
    pending = list(
        await db.scalars(
            select(Anomaly).where(
                Anomaly.user_id == user_id, Anomaly.notify.is_(True), Anomaly.notified_at.is_(None)
            )
        )
    )
    for a in pending:
        await _queue(db, user_id, "anomaly_alert", {"anomaly_id": a.id, "text": a.explanation_he or ""}, now)
        a.notified_at = now
    return len(pending)


async def queue_otp_skip_note(
    db: AsyncSession, user_id: int, company: str, now: datetime | None = None
) -> None:
    await _queue(
        db,
        user_id,
        "sync_needs_upload",
        {"company": COMPANY_LABELS.get(company, company)},
        now or datetime.now(UTC),
    )


async def queue_text(db: AsyncSession, user_id: int, text: str, now: datetime | None = None) -> None:
    """A reply inside the 24h window (e.g. confirming a button tap) — never delayed by quiet hours."""
    msg = OutboundMessage(
        user_id=user_id,
        channel="whatsapp",
        template="text",
        payload=json.dumps({"text": text}, ensure_ascii=False),
        not_before=now or datetime.now(UTC),
        attempts=0,
    )
    db.add(msg)
    await db.flush()


async def send_outbox(db: AsyncSession, client: WhatsAppClient | None, now: datetime | None = None) -> int:
    now = now or datetime.now(UTC)
    due = list(
        await db.scalars(
            select(OutboundMessage)
            .where(
                OutboundMessage.sent_at.is_(None),
                OutboundMessage.not_before <= now,
                OutboundMessage.attempts < MAX_ATTEMPTS,
            )
            .order_by(OutboundMessage.id)
            .limit(50)
        )
    )
    sent = 0
    for msg in due:
        msg.attempts += 1
        settings = await db.get(UserSettings, msg.user_id)
        to = settings.whatsapp_number if settings else None
        payload = json.loads(msg.payload)
        if client is None or not to:
            msg.error = "not_configured"
            continue
        # Last line of defence: nothing that looks like a one-time code ever leaves the server.
        if any(is_otp(str(v)) for v in payload.values()):
            msg.error, msg.attempts = "blocked_otp", MAX_ATTEMPTS
            continue
        try:
            if msg.template == "anomaly_alert":
                aid = payload["anomaly_id"]
                msg.provider_id = await client.send_template(
                    to, "anomaly_alert", [payload["text"]], [f"anomaly:{aid}:ok", f"anomaly:{aid}:suspicious"]
                )
            elif msg.template == "sync_needs_upload":
                msg.provider_id = await client.send_template(to, "sync_needs_upload", [payload["company"]])
            else:
                msg.provider_id = await client.send_text(to, payload["text"])
            msg.sent_at, msg.error = datetime.now(UTC), None
            sent += 1
        except WhatsAppError as exc:
            msg.error = str(exc)[:200]
            log.warning("whatsapp send failed id=%s error=%s", msg.id, msg.error)
    await db.flush()
    return sent


async def send_outbox_job(ctx: dict) -> int:
    from app.db import SessionLocal

    try:
        client: WhatsAppClient | None = WhatsAppClient()
    except WhatsAppError:
        client = None
    async with SessionLocal() as db:
        sent = await send_outbox(db, client)
        await db.commit()
    return sent
