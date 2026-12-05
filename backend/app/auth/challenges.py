"""Short-lived WebAuthn challenges, kept in Redis for 5 minutes and usable once."""

from __future__ import annotations

import json
import secrets
from typing import Protocol

from redis.asyncio import Redis

from app.config import get_settings

TTL_SECONDS = 300


class ChallengeStore(Protocol):
    async def put(self, value: dict) -> str: ...
    async def pop(self, nonce: str) -> dict | None: ...


class RedisChallengeStore:
    def __init__(self, redis: Redis) -> None:
        self._redis = redis

    async def put(self, value: dict) -> str:
        nonce = secrets.token_urlsafe(24)
        await self._redis.set(f"family-hub:webauthn:{nonce}", json.dumps(value), ex=TTL_SECONDS)
        return nonce

    async def pop(self, nonce: str) -> dict | None:
        raw = await self._redis.getdel(f"family-hub:webauthn:{nonce}")
        return json.loads(raw) if raw else None


_store: RedisChallengeStore | None = None


def get_challenge_store() -> ChallengeStore:
    global _store
    if _store is None:
        _store = RedisChallengeStore(Redis.from_url(get_settings().redis_url))
    return _store
