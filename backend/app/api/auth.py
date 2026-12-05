"""Passkey (WebAuthn) login.

* First run: no passkey exists yet → the owner registers with SETUP_TOKEN from deploy/.env.
* Later: a logged-in user may add more passkeys (phone + laptop). Inviting a second family member
  is a later phase; the schema already supports it.
"""

from __future__ import annotations

import hmac
import json
from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from webauthn import (
    generate_authentication_options,
    generate_registration_options,
    options_to_json,
    verify_authentication_response,
    verify_registration_response,
)
from webauthn.helpers import base64url_to_bytes, bytes_to_base64url
from webauthn.helpers.exceptions import InvalidAuthenticationResponse, InvalidRegistrationResponse
from webauthn.helpers.structs import (
    AuthenticatorSelectionCriteria,
    PublicKeyCredentialDescriptor,
    ResidentKeyRequirement,
    UserVerificationRequirement,
)

from app.auth.challenges import ChallengeStore, get_challenge_store
from app.auth.sessions import end_session, optional_user, start_session
from app.config import get_settings
from app.db import get_session
from app.models import User
from app.models.auth import Authenticator

router = APIRouter(prefix="/api/auth", tags=["auth"])


class RegisterOptionsIn(BaseModel):
    setup_token: str | None = None
    email: str = Field(default="owner@family-hub.local", max_length=255)
    display_name: str = Field(default="Owner", max_length=100)


class VerifyIn(BaseModel):
    nonce: str
    credential: dict[str, Any]


async def _passkey_count(db: AsyncSession) -> int:
    return await db.scalar(select(func.count()).select_from(Authenticator)) or 0


@router.get("/state")
async def state(db: AsyncSession = Depends(get_session), user: User | None = Depends(optional_user)) -> dict:
    return {
        "setup_required": await _passkey_count(db) == 0,
        "user": {"id": user.id, "display_name": user.display_name} if user else None,
    }


@router.post("/register/options")
async def register_options(
    body: RegisterOptionsIn,
    db: AsyncSession = Depends(get_session),
    user: User | None = Depends(optional_user),
    store: ChallengeStore = Depends(get_challenge_store),
) -> dict:
    settings = get_settings()
    if await _passkey_count(db) == 0:
        expected = settings.setup_token.get_secret_value() if settings.setup_token else ""
        if not expected or not hmac.compare_digest(expected, body.setup_token or ""):
            raise HTTPException(status_code=403, detail="invalid setup token")
        user_id, email, name = None, body.email, body.display_name
        existing: list[bytes] = []
    elif user is None:
        raise HTTPException(status_code=401, detail="not authenticated")
    else:
        user_id, email, name = user.id, user.email, user.display_name
        existing = list(
            await db.scalars(select(Authenticator.credential_id).where(Authenticator.user_id == user.id))
        )

    options = generate_registration_options(
        rp_id=settings.webauthn_rp_id,
        rp_name=settings.webauthn_rp_name,
        user_name=email,
        user_display_name=name,
        authenticator_selection=AuthenticatorSelectionCriteria(
            resident_key=ResidentKeyRequirement.REQUIRED,
            user_verification=UserVerificationRequirement.REQUIRED,
        ),
        exclude_credentials=[PublicKeyCredentialDescriptor(id=c) for c in existing],
    )
    nonce = await store.put(
        {
            "kind": "register",
            "challenge": bytes_to_base64url(options.challenge),
            "user_id": user_id,
            "email": email,
            "display_name": name,
        }
    )
    return {"nonce": nonce, "options": json.loads(options_to_json(options))}


@router.post("/register/verify")
async def register_verify(
    body: VerifyIn,
    response: Response,
    db: AsyncSession = Depends(get_session),
    store: ChallengeStore = Depends(get_challenge_store),
) -> dict:
    settings = get_settings()
    pending = await store.pop(body.nonce)
    if not pending or pending["kind"] != "register":
        raise HTTPException(status_code=400, detail="challenge expired")
    if pending["user_id"] is None and await _passkey_count(db) > 0:
        raise HTTPException(status_code=403, detail="owner already registered")
    try:
        verified = verify_registration_response(
            credential=body.credential,
            expected_challenge=base64url_to_bytes(pending["challenge"]),
            expected_rp_id=settings.webauthn_rp_id,
            expected_origin=settings.webauthn_origin,
            require_user_verification=True,
        )
    except InvalidRegistrationResponse as exc:
        raise HTTPException(status_code=400, detail="passkey registration failed") from exc

    if pending["user_id"] is None:
        user = User(email=pending["email"], display_name=pending["display_name"], role="owner")
        db.add(user)
        await db.flush()
        user_id = user.id
    else:
        user_id = pending["user_id"]
    transports = body.credential.get("response", {}).get("transports") or []
    db.add(
        Authenticator(
            user_id=user_id,
            credential_id=verified.credential_id,
            public_key=verified.credential_public_key,
            sign_count=verified.sign_count,
            transports=",".join(transports)[:100] or None,
        )
    )
    await db.flush()
    await start_session(db, response, user_id)
    return {"ok": True}


@router.post("/login/options")
async def login_options(store: ChallengeStore = Depends(get_challenge_store)) -> dict:
    # Discoverable credentials: the browser offers the passkeys it has for this site, no username needed.
    options = generate_authentication_options(
        rp_id=get_settings().webauthn_rp_id, user_verification=UserVerificationRequirement.REQUIRED
    )
    nonce = await store.put({"kind": "login", "challenge": bytes_to_base64url(options.challenge)})
    return {"nonce": nonce, "options": json.loads(options_to_json(options))}


@router.post("/login/verify")
async def login_verify(
    body: VerifyIn,
    response: Response,
    db: AsyncSession = Depends(get_session),
    store: ChallengeStore = Depends(get_challenge_store),
) -> dict:
    settings = get_settings()
    pending = await store.pop(body.nonce)
    if not pending or pending["kind"] != "login":
        raise HTTPException(status_code=400, detail="challenge expired")
    try:
        credential_id = base64url_to_bytes(str(body.credential.get("rawId") or body.credential.get("id")))
    except Exception as exc:
        raise HTTPException(status_code=400, detail="bad credential") from exc
    auth = await db.scalar(select(Authenticator).where(Authenticator.credential_id == credential_id))
    if auth is None:
        raise HTTPException(status_code=401, detail="unknown passkey")
    try:
        verified = verify_authentication_response(
            credential=body.credential,
            expected_challenge=base64url_to_bytes(pending["challenge"]),
            expected_rp_id=settings.webauthn_rp_id,
            expected_origin=settings.webauthn_origin,
            credential_public_key=auth.public_key,
            credential_current_sign_count=auth.sign_count,
            require_user_verification=True,
        )
    except InvalidAuthenticationResponse as exc:
        raise HTTPException(status_code=401, detail="passkey login failed") from exc
    auth.sign_count = verified.new_sign_count
    auth.last_used_at = datetime.now(UTC)
    await start_session(db, response, auth.user_id)
    return {"ok": True}


@router.post("/logout")
async def logout(request: Request, response: Response, db: AsyncSession = Depends(get_session)) -> dict:
    await end_session(db, request, response)
    return {"ok": True}
