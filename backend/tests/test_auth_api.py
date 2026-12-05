from types import SimpleNamespace

import pytest
from pydantic import SecretStr
from sqlalchemy import func, select
from webauthn.helpers.exceptions import InvalidAuthenticationResponse

import app.api.auth as auth_api
from app.config import get_settings
from app.models import User
from app.models.auth import Authenticator

CRED = {"id": "AQID", "rawId": "AQID", "response": {"transports": ["internal"]}, "type": "public-key"}


@pytest.fixture
def setup_token(monkeypatch) -> str:
    monkeypatch.setattr(get_settings(), "setup_token", SecretStr("s3cret-setup"))
    return "s3cret-setup"


async def test_state_before_setup(api) -> None:
    assert (await api.get("/api/auth/state")).json() == {"setup_required": True, "user": None}


async def test_owner_registration_requires_setup_token(api, setup_token) -> None:
    assert (await api.post("/api/auth/register/options", json={"setup_token": "wrong"})).status_code == 403
    assert (await api.post("/api/auth/register/options", json={})).status_code == 403


async def test_no_setup_token_configured_blocks_registration(api, monkeypatch) -> None:
    monkeypatch.setattr(get_settings(), "setup_token", None)
    assert (await api.post("/api/auth/register/options", json={"setup_token": ""})).status_code == 403


async def test_register_then_login(api, db, setup_token, monkeypatch) -> None:
    r = await api.post(
        "/api/auth/register/options",
        json={"setup_token": setup_token, "email": "a@b.test", "display_name": "אבי"},
    )
    assert r.status_code == 200
    body = r.json()
    assert body["options"]["rp"]["id"] == "localhost"
    assert body["options"]["authenticatorSelection"]["userVerification"] == "required"

    monkeypatch.setattr(
        auth_api,
        "verify_registration_response",
        lambda **kw: SimpleNamespace(
            credential_id=b"\x01\x02\x03", credential_public_key=b"pk", sign_count=0
        ),
    )
    r = await api.post("/api/auth/register/verify", json={"nonce": body["nonce"], "credential": CRED})
    assert r.status_code == 200 and "fh_session" in r.headers["set-cookie"]
    assert "httponly" in r.headers["set-cookie"].lower()
    state = (await api.get("/api/auth/state")).json()
    assert state["setup_required"] is False and state["user"]["display_name"] == "אבי"

    # The nonce is single-use.
    r = await api.post("/api/auth/register/verify", json={"nonce": body["nonce"], "credential": CRED})
    assert r.status_code == 400

    # A second owner cannot be created with the setup token once a passkey exists.
    api.cookies.clear()
    assert (
        await api.post("/api/auth/register/options", json={"setup_token": setup_token})
    ).status_code == 401

    opts = (await api.post("/api/auth/login/options")).json()
    monkeypatch.setattr(
        auth_api, "verify_authentication_response", lambda **kw: SimpleNamespace(new_sign_count=5)
    )
    r = await api.post("/api/auth/login/verify", json={"nonce": opts["nonce"], "credential": CRED})
    assert r.status_code == 200
    assert (await db.scalar(select(Authenticator))).sign_count == 5
    assert (await api.get("/api/auth/state")).json()["user"] is not None

    await api.post("/api/auth/logout")
    api.cookies.clear()
    assert (await api.get("/api/auth/state")).json()["user"] is None
    assert await db.scalar(select(func.count()).select_from(User)) == 1


async def test_login_rejects_unknown_and_invalid(api, db, user, monkeypatch) -> None:
    opts = (await api.post("/api/auth/login/options")).json()
    r = await api.post("/api/auth/login/verify", json={"nonce": opts["nonce"], "credential": CRED})
    assert r.status_code == 401

    db.add(Authenticator(user_id=user.id, credential_id=b"\x01\x02\x03", public_key=b"pk", sign_count=0))
    await db.commit()

    def bad(**kw):
        raise InvalidAuthenticationResponse("nope")

    monkeypatch.setattr(auth_api, "verify_authentication_response", bad)
    opts = (await api.post("/api/auth/login/options")).json()
    r = await api.post("/api/auth/login/verify", json={"nonce": opts["nonce"], "credential": CRED})
    assert r.status_code == 401 and "fh_session" not in r.headers.get("set-cookie", "")
    r = await api.post("/api/auth/login/verify", json={"nonce": "expired", "credential": CRED})
    assert r.status_code == 400


async def test_logged_in_user_can_add_passkey(logged_in, db, user) -> None:
    db.add(Authenticator(user_id=user.id, credential_id=b"\x09", public_key=b"pk", sign_count=0))
    await db.commit()
    r = await logged_in.post("/api/auth/register/options", json={})
    assert r.status_code == 200
    assert r.json()["options"]["excludeCredentials"][0]["id"] == "CQ"
