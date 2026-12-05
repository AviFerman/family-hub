"""card_sync: pull card transactions through the internal scraper service.

Daily at 05:30 (Asia/Jerusalem). First sync per company fetches 12 months; later syncs 45 days
(overlap catches late postings; dedup makes it idempotent). If a site asks for an OTP the run is
recorded as ``skipped_otp_required`` and the owner is told to upload a file instead.
"""

from __future__ import annotations

import logging
from collections import Counter
from datetime import UTC, date, datetime

import httpx
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.finance import credentials
from app.ingest.scraped import SOURCE, to_parse_result
from app.ingest.service import IngestStats, history_start, ingest
from app.jobs.finance import after_ingest
from app.models.finance import Account, ScraperRun, SecretVault

log = logging.getLogger(__name__)
SCRAPE_TIMEOUT = httpx.Timeout(300.0, connect=10.0)


async def _first_run(db: AsyncSession, user_id: int, company: str) -> bool:
    ok = await db.scalar(
        select(ScraperRun.id).where(
            ScraperRun.user_id == user_id, ScraperRun.company == company, ScraperRun.status == "ok"
        )
    )
    return ok is None


async def sync_company(
    db: AsyncSession, user_id: int, company: str, client: httpx.AsyncClient, today: date | None = None
) -> tuple[ScraperRun | None, IngestStats | None]:
    creds = await credentials.load(db, user_id, company)
    if creds is None:
        return None, None
    today = today or datetime.now(UTC).date()
    start = history_start(today, first_run=await _first_run(db, user_id, company))
    run = ScraperRun(user_id=user_id, company=company, status="running", started_at=datetime.now(UTC))
    db.add(run)
    await db.commit()

    stats = None
    try:
        response = await client.post(
            f"{get_settings().scraper_url}/scrape",
            json={"company": company, "credentials": creds, "startDate": start.isoformat()},
            timeout=SCRAPE_TIMEOUT,
        )
        response.raise_for_status()
        body = response.json()
    except (httpx.HTTPError, ValueError):
        body = {"status": "failed", "errorType": "SCRAPER_UNREACHABLE"}
    finally:
        creds = None  # drop plaintext as early as possible

    status = body.get("status")
    if status == "ok":
        result, dropped = to_parse_result(company, body)
        stats = await ingest(db, user_id, result, scraper_run_id=run.id)
        run.status, run.rows_imported, run.rows_skipped = "ok", stats.imported, stats.skipped + dropped
        await db.execute(
            update(Account)
            .where(Account.user_id == user_id, Account.institution == SOURCE[company])
            .values(last_synced_at=datetime.now(UTC), scrape_enabled=True)
        )
    elif status == "skipped_otp_required":
        run.status = "skipped_otp_required"
    else:
        run.status, run.error = "failed", str(body.get("errorType") or "GENERIC")[:64]
    run.finished_at = datetime.now(UTC)
    await db.commit()
    if stats is not None:
        await after_ingest(db, user_id, stats.new_transaction_ids)
    elif run.status == "skipped_otp_required":
        from app.notify.outbox import queue_otp_skip_note

        await queue_otp_skip_note(db, user_id, company)
        await db.commit()
    log.info("card_sync company=%s status=%s rows=%s", company, run.status, run.rows_imported)
    return run, stats


async def sync_all(db: AsyncSession, client: httpx.AsyncClient) -> list[ScraperRun]:
    pairs = (
        await db.execute(
            select(SecretVault.user_id, SecretVault.label).where(SecretVault.kind == credentials.KIND)
        )
    ).all()
    runs = []
    for user_id, company in pairs:
        run, _ = await sync_company(db, user_id, company, client)
        if run is not None:
            runs.append(run)
    return runs


async def card_sync(ctx: dict) -> dict[str, int]:
    from app.db import SessionLocal

    async with SessionLocal() as db, httpx.AsyncClient() as client:
        runs = await sync_all(db, client)
    return dict(Counter(r.status for r in runs))


async def card_sync_one(ctx: dict, user_id: int, company: str) -> str:
    from app.db import SessionLocal

    async with SessionLocal() as db, httpx.AsyncClient() as client:
        run, _ = await sync_company(db, user_id, company, client)
    return run.status if run else "no_credentials"
