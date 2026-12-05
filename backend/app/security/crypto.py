"""Symmetric encryption for secrets at rest (card-site credentials, later health data).

Fernet (AES-128-CBC + HMAC-SHA256) with a key from the environment: MASTER_KEY for credentials,
HEALTH_KEY for health columns (phase 7). Keys are 32 random bytes, urlsafe-base64 encoded.
"""

from __future__ import annotations

import json
from typing import Any

from cryptography.fernet import Fernet, InvalidToken


class CryptoError(RuntimeError):
    pass


class Vault:
    def __init__(self, key: str | None) -> None:
        if not key:
            raise CryptoError("encryption key is not configured")
        try:
            self._fernet = Fernet(key.encode())
        except (ValueError, TypeError) as exc:
            raise CryptoError("encryption key is invalid") from exc

    def encrypt(self, data: dict[str, Any]) -> bytes:
        return self._fernet.encrypt(json.dumps(data, ensure_ascii=False).encode())

    def decrypt(self, token: bytes) -> dict[str, Any]:
        try:
            return json.loads(self._fernet.decrypt(token))
        except InvalidToken as exc:
            raise CryptoError("cannot decrypt: wrong key or corrupted data") from exc


def master_vault() -> Vault:
    from app.config import get_settings

    key = get_settings().master_key
    return Vault(key.get_secret_value() if key else None)
