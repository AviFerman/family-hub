"""arq worker: background jobs and cron schedules (Asia/Jerusalem). Agents are registered here per phase."""

from datetime import UTC, datetime
from zoneinfo import ZoneInfo

from arq import cron
from arq.connections import RedisSettings

from app.config import get_settings
from app.jobs.card_sync import card_sync, card_sync_one
from app.jobs.uploads import process_upload

settings = get_settings()


async def heartbeat(ctx: dict) -> str:
    """Proves the worker and scheduler are alive; replaced by real jobs from phase 1."""
    now = datetime.now(UTC).isoformat()
    await ctx["redis"].set("family-hub:worker:heartbeat", now)
    return now


class WorkerSettings:
    functions = [heartbeat, process_upload, card_sync, card_sync_one]
    cron_jobs = [
        cron(heartbeat, minute={0, 15, 30, 45}),
        cron(card_sync, hour={5}, minute={30}, timeout=60 * 60),
    ]
    redis_settings = RedisSettings.from_dsn(settings.redis_url)
    timezone = ZoneInfo(settings.timezone)
