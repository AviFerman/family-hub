"""FastAPI application. Phase 0: health endpoint only."""

from fastapi import FastAPI
from redis.asyncio import Redis
from sqlalchemy import text

from app.config import get_settings
from app.db import engine

app = FastAPI(title="Family Hub API", version="0.1.0")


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
