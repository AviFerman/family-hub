"""Shared fixtures. DB tests need TEST_DATABASE_URL (a disposable Postgres; CI provides one) and are
skipped without it. The schema is rebuilt once per run from the models; Alembic itself is exercised
by the compose job, which starts the API with ``alembic upgrade head``."""

from __future__ import annotations

import asyncio
import importlib.util
import os
from collections.abc import AsyncIterator
from pathlib import Path

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.models import Base, User
from app.models.finance import Category

TEST_DATABASE_URL = os.environ.get("TEST_DATABASE_URL")
_MIGRATION = Path(__file__).parents[1] / "alembic" / "versions" / "0002_finance.py"


def _seed_categories() -> list[tuple[str, str, bool]]:
    spec = importlib.util.spec_from_file_location("m0002", _MIGRATION)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.CATEGORIES


@pytest.fixture(scope="session")
def _schema() -> str:
    if not TEST_DATABASE_URL:
        pytest.skip("TEST_DATABASE_URL not set")

    async def build() -> None:
        engine = create_async_engine(TEST_DATABASE_URL)
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.drop_all)
            await conn.run_sync(Base.metadata.create_all)
        await engine.dispose()

    asyncio.run(build())
    return TEST_DATABASE_URL


@pytest.fixture
async def db(_schema: str) -> AsyncIterator[AsyncSession]:
    engine = create_async_engine(_schema)
    async with engine.begin() as conn:
        tables = ", ".join(t.name for t in Base.metadata.sorted_tables)
        await conn.execute(text(f"TRUNCATE {tables} RESTART IDENTITY CASCADE"))
    async with async_sessionmaker(engine, expire_on_commit=False)() as session:
        session.add_all(Category(name_he=n, icon=i, is_spending=s) for n, i, s in _seed_categories())
        await session.commit()
        yield session
    await engine.dispose()


@pytest.fixture
async def user(db: AsyncSession) -> User:
    u = User(email="owner@example.test", display_name="ישראל")
    db.add(u)
    await db.commit()
    return u


@pytest.fixture
def finance_on(monkeypatch) -> None:
    """Finance is off by default (FINANCE_ENABLED=false); finance tests switch it on."""
    from app.config import get_settings

    monkeypatch.setattr(get_settings(), "finance_enabled", True)


class MemoryChallengeStore:
    def __init__(self) -> None:
        self.data: dict[str, dict] = {}

    async def put(self, value: dict) -> str:
        nonce = f"n{len(self.data)}"
        self.data[nonce] = value
        return nonce

    async def pop(self, nonce: str) -> dict | None:
        return self.data.pop(nonce, None)


class FakeQueue:
    def __init__(self) -> None:
        self.jobs: list[tuple] = []

    async def enqueue_job(self, function: str, *args, **kwargs) -> None:
        self.jobs.append((function, *args))


@pytest.fixture
async def api(db: AsyncSession, tmp_path, monkeypatch):
    """HTTP client against the app, using the test DB, an in-memory challenge store and job queue."""
    from httpx import ASGITransport, AsyncClient

    from app.auth.challenges import get_challenge_store
    from app.config import get_settings
    from app.db import get_session
    from app.jobs.queue import get_job_queue
    from app.main import app

    store, queue = MemoryChallengeStore(), FakeQueue()

    async def session_override():
        yield db

    app.dependency_overrides[get_session] = session_override
    app.dependency_overrides[get_challenge_store] = lambda: store
    app.dependency_overrides[get_job_queue] = lambda: queue
    monkeypatch.setattr(get_settings(), "upload_dir", str(tmp_path / "uploads"))
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        client.store, client.queue = store, queue  # type: ignore[attr-defined]
        yield client
    app.dependency_overrides.clear()


@pytest.fixture
async def logged_in(api, db: AsyncSession, user: User):
    from fastapi import Response

    from app.auth.sessions import COOKIE, start_session

    response = Response()
    await start_session(db, response, user.id)
    token = response.headers["set-cookie"].split(";")[0].split("=", 1)[1]
    api.cookies.set(COOKIE, token)
    return api
