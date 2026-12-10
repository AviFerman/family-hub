"""arq worker: background jobs and cron schedules (Asia/Jerusalem). Agents are registered here per phase."""

from datetime import UTC, datetime
from zoneinfo import ZoneInfo

from arq import cron
from arq.connections import RedisSettings

from app.config import get_settings
from app.jobs.card_sync import card_sync, card_sync_one
from app.jobs.finance import finance_insights
from app.jobs.uploads import process_upload
from app.notify.outbox import send_outbox_job

settings = get_settings()


async def heartbeat(ctx: dict) -> str:
    """Proves the worker and scheduler are alive; replaced by real jobs from phase 1."""
    now = datetime.now(UTC).isoformat()
    await ctx["redis"].set("family-hub:worker:heartbeat", now)
    return now


def jobs(finance: bool) -> tuple[list, list]:
    """Worker functions and cron schedules. Finance jobs are registered only while finance is switched on."""
    functions = [heartbeat, send_outbox_job]
    cron_jobs = [
        cron(heartbeat, minute={0, 15, 30, 45}),
        cron(send_outbox_job, minute=set(range(60))),
    ]
    if finance:
        functions += [process_upload, card_sync, card_sync_one, finance_insights]
        cron_jobs += [
            cron(card_sync, hour={5}, minute={30}, timeout=60 * 60),
            cron(finance_insights, weekday=6, hour={8}, minute={10}),  # Sunday morning
        ]
    return functions, cron_jobs


_functions, _cron_jobs = jobs(settings.finance_enabled)


class WorkerSettings:
    functions = _functions
    cron_jobs = _cron_jobs
    redis_settings = RedisSettings.from_dsn(settings.redis_url)
    timezone = ZoneInfo(settings.timezone)
