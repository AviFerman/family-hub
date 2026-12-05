from fastapi.testclient import TestClient

import app.main as main


def test_health_ok(monkeypatch) -> None:
    async def ok() -> bool:
        return True

    monkeypatch.setattr(main, "_check_db", ok)
    monkeypatch.setattr(main, "_check_redis", ok)
    body = TestClient(main.app).get("/health").json()
    assert body["status"] == "ok"


def test_health_degraded(monkeypatch) -> None:
    async def ok() -> bool:
        return True

    async def down() -> bool:
        return False

    monkeypatch.setattr(main, "_check_db", ok)
    monkeypatch.setattr(main, "_check_redis", down)
    body = TestClient(main.app).get("/health").json()
    assert body == {"status": "degraded", "db": True, "redis": False, "version": "0.2.0"}
