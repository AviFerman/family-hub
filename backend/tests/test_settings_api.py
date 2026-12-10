import pytest
from cryptography.fernet import Fernet
from pydantic import SecretStr

from app.config import get_settings


@pytest.fixture
def master_key(monkeypatch):
    monkeypatch.setattr(get_settings(), "master_key", SecretStr(Fernet.generate_key().decode()))


@pytest.mark.usefixtures("finance_on")
async def test_requires_login(api) -> None:
    assert (await api.get("/api/settings")).status_code == 401
    assert (await api.put("/api/settings/cards/max", json={"credentials": {}})).status_code == 401


@pytest.mark.usefixtures("finance_on")
async def test_defaults_and_update(logged_in) -> None:
    s = (await logged_in.get("/api/settings")).json()
    assert (s["quiet_start"], s["quiet_end"], s["high_amount_floor_ils"]) == ("22:00", "07:00", 300)
    assert {c["company"] for c in s["supported_companies"]} == {"isracard", "amex", "max", "visaCal"}

    r = await logged_in.put(
        "/api/settings", json={"whatsapp_number": "050-123-4567", "high_amount_floor_ils": 500}
    )
    assert r.status_code == 200
    assert r.json()["whatsapp_number"] == "972501234567" and r.json()["high_amount_floor_ils"] == 500
    assert (await logged_in.put("/api/settings", json={"whatsapp_number": "abc"})).status_code == 422
    r = await logged_in.put("/api/settings", json={"whatsapp_number": None, "quiet_start": "23:00"})
    assert r.json()["whatsapp_number"] is None and r.json()["quiet_start"] == "23:00"


@pytest.mark.usefixtures("finance_on")
async def test_card_credentials_are_write_only(logged_in, master_key) -> None:
    creds = {"username": "avi", "password": "Sup3rSecret"}
    assert (await logged_in.put("/api/settings/cards/max", json={"credentials": creds})).status_code == 204
    r = await logged_in.get("/api/settings")
    assert "Sup3rSecret" not in r.text and "avi" not in r.text
    assert r.json()["cards"][0]["company"] == "max" and r.json()["cards"][0]["last_run"] is None

    bad = await logged_in.put("/api/settings/cards/max", json={"credentials": {"username": "x"}})
    assert bad.status_code == 422
    assert (await logged_in.post("/api/settings/cards/max/sync")).status_code == 202
    assert logged_in.queue.jobs[-1][0] == "card_sync_one"
    assert (await logged_in.post("/api/settings/cards/amex/sync")).status_code == 404
    assert (await logged_in.delete("/api/settings/cards/max")).status_code == 204
    assert (await logged_in.get("/api/settings")).json()["cards"] == []


@pytest.mark.usefixtures("finance_on")
async def test_missing_master_key(logged_in, monkeypatch) -> None:
    monkeypatch.setattr(get_settings(), "master_key", None)
    r = await logged_in.put(
        "/api/settings/cards/max", json={"credentials": {"username": "u", "password": "p"}}
    )
    assert r.status_code == 503
