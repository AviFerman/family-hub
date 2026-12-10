"""FastAPI application."""

from fastapi import FastAPI
from redis.asyncio import Redis
from sqlalchemy import text

from app.api import auth, finance, overview, settings, uploads, webhooks
from app.config import get_settings
from app.db import engine

app = FastAPI(title="Family Hub API", version="0.2.0", docs_url=None, redoc_url=None, openapi_url=None)
app.include_router(auth.router)
app.include_router(overview.router)
app.include_router(uploads.router)
app.include_router(finance.router)
app.include_router(settings.router)
app.include_router(webhooks.router)


async def _check_db() -> bool:
    try:
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        return True
    except Exception:
        return False


async def _check_redis() -> bool:
    redis = Redis.from_url(get_settings().redis_url)
    try:
        return bool(await redis.ping())
    except Exception:
        return False
    finally:
        await redis.aclose()


@app.get("/health")
async def health() -> dict[str, object]:
    db_ok, redis_ok = await _check_db(), await _check_redis()
    return {
        "status": "ok" if db_ok and redis_ok else "degraded",
        "db": db_ok,
        "redis": redis_ok,
        "version": app.version,
    }
