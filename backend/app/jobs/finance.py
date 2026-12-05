"""Finance pipeline: after every import → categorize → detect anomalies → queue alerts.
Weekly: saving tips."""

from __future__ import annotations

import logging
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.anomaly import Finding, detect
from app.agents.categorizer import categorize
from app.agents.finance_insights import generate
from app.models import User

log = logging.getLogger(__name__)


async def after_ingest(db: AsyncSession, user_id: int, transaction_ids: list[int]) -> list[Finding]:
    """Runs in the worker right after new rows are stored. Commits."""
    stats = await categorize(db, user_id)
    findings = await detect(db, user_id, transaction_ids)
    await db.commit()
    log.info(
        "after_ingest new=%s ai=%s left=%s anomalies=%s",
        len(transaction_ids),
        stats.sent_to_ai,
        stats.left,
        len(findings),
    )
    if any(f.notify for f in findings):
        from app.notify.outbox import queue_anomaly_alerts

        await queue_anomaly_alerts(db, user_id)
        await db.commit()
    return findings


async def finance_insights(ctx: dict) -> int:
    from app.db import SessionLocal

    count = 0
    async with SessionLocal() as db:
        for user_id in await db.scalars(select(User.id)):
            count += len(await generate(db, user_id, datetime.now(UTC).date()))
            await db.commit()
    return count
