"""Settings page API: WhatsApp number, quiet hours, alert floor; card logins (write-only, finance only)."""

from __future__ import annotations

import re
from datetime import time

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_finance
from app.auth.sessions import current_user
from app.config import get_settings
from app.db import get_session
from app.finance import credentials
from app.jobs.queue import JobQueue, get_job_queue
from app.models import User
from app.models.finance import ScraperRun, UserSettings
from app.security.crypto import CryptoError

router = APIRouter(prefix="/api/settings", tags=["settings"])


class SettingsIn(BaseModel):
    whatsapp_number: str | None = None
    quiet_start: time | None = None
    quiet_end: time | None = None
    high_amount_floor_ils: int | None = Field(default=None, ge=50, le=100_000)

    @field_validator("whatsapp_number")
    @classmethod
    def e164(cls, v: str | None) -> str | None:
        if v is None or v == "":
            return None
        digits = re.sub(r"[\s\-+()]", "", v)
        if digits.startswith("0"):
            digits = "972" + digits[1:]  # 050-1234567 → 972501234567
        if not re.fullmatch(r"\d{10,15}", digits):
            raise ValueError("phone number must be international, e.g. 972501234567")
        return digits


class CredentialsIn(BaseModel):
    credentials: dict[str, str]


async def get_or_create_settings(db: AsyncSession, user_id: int) -> UserSettings:
    row = await db.get(UserSettings, user_id)
    if row is None:
        row = UserSettings(
            user_id=user_id, quiet_start=time(22), quiet_end=time(7), high_amount_floor_agorot=30000
        )
        db.add(row)
        await db.flush()
    return row


async def _card_rows(db: AsyncSession, user_id: int) -> list[dict]:
    out = []
    for row in await credentials.saved(db, user_id):
        last = await db.scalar(
            select(ScraperRun)
            .where(ScraperRun.user_id == user_id, ScraperRun.company == row.label)
            .order_by(ScraperRun.id.desc())
            .limit(1)
        )
        out.append(
            {
                "company": row.label,
                "label": credentials.COMPANY_LABELS.get(row.label, row.label),
                "saved_at": row.updated_at.isoformat() if row.updated_at else None,
                "last_run": {
                    "status": last.status,
                    "finished_at": last.finished_at.isoformat() if last.finished_at else None,
                    "rows_imported": last.rows_imported,
                    "error": last.error,
                }
                if last
                else None,
            }
        )
    return out


@router.get("")
async def read_settings(user: User = Depends(current_user), db: AsyncSession = Depends(get_session)) -> dict:
    s = await get_or_create_settings(db, user.id)
    await db.commit()
    finance = get_settings().finance_enabled
    return {
        "finance_enabled": finance,
        "whatsapp_number": s.whatsapp_number,
        "quiet_start": s.quiet_start.strftime("%H:%M"),
        "quiet_end": s.quiet_end.strftime("%H:%M"),
        "high_amount_floor_ils": s.high_amount_floor_agorot // 100,
        "cards": await _card_rows(db, user.id) if finance else [],
        "supported_companies": [
            {"company": c, "label": credentials.COMPANY_LABELS[c], "fields": list(f)}
            for c, f in credentials.LOGIN_FIELDS.items()
        ]
        if finance
        else [],
    }


@router.put("")
async def update_settings(
    body: SettingsIn, user: User = Depends(current_user), db: AsyncSession = Depends(get_session)
) -> dict:
    s = await get_or_create_settings(db, user.id)
    fields = body.model_fields_set
    if "whatsapp_number" in fields:
        s.whatsapp_number = body.whatsapp_number
    if body.quiet_start is not None:
        s.quiet_start = body.quiet_start
    if body.quiet_end is not None:
        s.quiet_end = body.quiet_end
    if body.high_amount_floor_ils is not None:
        s.high_amount_floor_agorot = body.high_amount_floor_ils * 100
    await db.commit()
    return await read_settings(user, db)


@router.put("/cards/{company}", status_code=204, dependencies=[Depends(require_finance)])
async def save_card(
    company: str,
    body: CredentialsIn,
    user: User = Depends(current_user),
    db: AsyncSession = Depends(get_session),
) -> Response:
    try:
        await credentials.save(db, user.id, company, body.credentials)
    except credentials.CredentialError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except CryptoError as exc:
        raise HTTPException(status_code=503, detail="MASTER_KEY is not configured on the server") from exc
    await db.commit()
    return Response(status_code=204)


@router.delete("/cards/{company}", status_code=204, dependencies=[Depends(require_finance)])
async def delete_card(
    company: str, user: User = Depends(current_user), db: AsyncSession = Depends(get_session)
) -> Response:
    await credentials.remove(db, user.id, company)
    await db.commit()
    return Response(status_code=204)


@router.post("/cards/{company}/sync", status_code=202, dependencies=[Depends(require_finance)])
async def sync_card(
    company: str,
    user: User = Depends(current_user),
    db: AsyncSession = Depends(get_session),
    queue: JobQueue = Depends(get_job_queue),
) -> dict:
    if company not in {r.label for r in await credentials.saved(db, user.id)}:
        raise HTTPException(status_code=404, detail="no saved login for this company")
    await queue.enqueue_job("card_sync_one", user.id, company)
    return {"queued": True}
