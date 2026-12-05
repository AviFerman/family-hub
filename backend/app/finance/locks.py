"""Serialize finance writes per user (uploads and scraper syncs may run in parallel worker jobs)."""

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

_NAMESPACE = 7_100_000


async def lock_user_finance(db: AsyncSession, user_id: int) -> None:
    """Transaction-scoped Postgres advisory lock; released on commit/rollback."""
    await db.execute(text("SELECT pg_advisory_xact_lock(:k)"), {"k": _NAMESPACE + user_id})
