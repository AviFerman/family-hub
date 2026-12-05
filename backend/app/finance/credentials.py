"""Card-site logins, encrypted with MASTER_KEY in ``secrets_vault``. Plaintext exists only in memory,
only inside the worker, only for the duration of one scraper call. The API never returns it."""

from __future__ import annotations

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.finance import SecretVault
from app.security.crypto import master_vault

KIND = "card_site"
# Same whitelist as scraper/src/scrape.js — password-only fields; no OTP token can be stored.
LOGIN_FIELDS: dict[str, tuple[str, ...]] = {
    "isracard": ("id", "card6Digits", "password"),
    "amex": ("id", "card6Digits", "password"),
    "max": ("username", "password"),
    "visaCal": ("username", "password"),
}
COMPANY_LABELS = {"isracard": "ישראכרט", "amex": "אמריקן אקספרס", "max": "מקס", "visaCal": "כאל"}


class CredentialError(ValueError):
    pass


def validate(company: str, creds: dict[str, str]) -> dict[str, str]:
    fields = LOGIN_FIELDS.get(company)
    if fields is None:
        raise CredentialError("unsupported company")
    if set(creds) != set(fields) or not all(isinstance(creds[f], str) and creds[f].strip() for f in fields):
        raise CredentialError(f"required fields: {', '.join(fields)}")
    if "card6Digits" in creds and not (creds["card6Digits"].isdigit() and len(creds["card6Digits"]) == 6):
        raise CredentialError("card6Digits must be 6 digits")
    return {f: creds[f].strip() for f in fields}


async def save(db: AsyncSession, user_id: int, company: str, creds: dict[str, str]) -> None:
    blob = master_vault().encrypt(validate(company, creds))
    row = await db.scalar(
        select(SecretVault).where(
            SecretVault.user_id == user_id, SecretVault.kind == KIND, SecretVault.label == company
        )
    )
    if row is None:
        db.add(SecretVault(user_id=user_id, kind=KIND, label=company, ciphertext=blob))
    else:
        row.ciphertext = blob


async def load(db: AsyncSession, user_id: int, company: str) -> dict[str, str] | None:
    row = await db.scalar(
        select(SecretVault.ciphertext).where(
            SecretVault.user_id == user_id, SecretVault.kind == KIND, SecretVault.label == company
        )
    )
    return master_vault().decrypt(row) if row else None


async def remove(db: AsyncSession, user_id: int, company: str) -> None:
    await db.execute(
        delete(SecretVault).where(
            SecretVault.user_id == user_id, SecretVault.kind == KIND, SecretVault.label == company
        )
    )


async def saved(db: AsyncSession, user_id: int) -> list[SecretVault]:
    rows = await db.scalars(
        select(SecretVault).where(SecretVault.user_id == user_id, SecretVault.kind == KIND)
    )
    return list(rows)
