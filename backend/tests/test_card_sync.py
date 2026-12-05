import json
from datetime import date

import httpx
import pytest
from cryptography.fernet import Fernet
from pydantic import SecretStr
from sqlalchemy import func, select

from app.config import get_settings
from app.finance import credentials
from app.ingest.scraped import to_parse_result
from app.jobs.card_sync import sync_all, sync_company
from app.models.finance import Account, OutboundMessage, ScraperRun, SecretVault, Transaction

ISRACARD = {"id": "000000018", "card6Digits": "123456", "password": "pw"}


def payload(*txns) -> dict:
    return {"status": "ok", "accounts": [{"accountNumber": "4580-1111", "txns": list(txns)}]}


def t(amount, date_utc="2026-11-01T22:00:00.000Z", **kw) -> dict:
    return {
        "date": date_utc,
        "processedDate": "2026-12-01T22:00:00.000Z",
        "chargedAmount": amount,
        "originalAmount": amount,
        "originalCurrency": "ILS",
        "description": kw.pop("description", "שופרסל דיל"),
        "status": "completed",
        **kw,
    }


@pytest.fixture
def master_key(monkeypatch):
    monkeypatch.setattr(get_settings(), "master_key", SecretStr(Fernet.generate_key().decode()))


def test_convert_scraper_payload() -> None:
    result, dropped = to_parse_result(
        "visaCal",
        payload(
            t(-120.5),
            t(30, description="זיכוי"),
            t(-50, originalAmount=-13.2, originalCurrency="USD", description="AMAZON"),
            t(-100, installments={"number": 2, "total": 3}, memo="תשלום 2 מתוך 3"),
            t(-1, description="קוד האימות שלך הוא 123456"),
            t(-10, status="pending"),
        ),
    )
    assert dropped == 1
    rows = result.transactions
    assert result.source == "cal" and {r.account_ref for r in rows} == {"1111"}
    assert rows[0].txn_date == date(2026, 11, 2) and rows[0].charge_date == date(2026, 12, 2)
    assert rows[0].amount_agorot == -12050 and rows[0].kind == "expense"
    assert rows[1].kind == "refund"
    assert (
        rows[2].is_foreign and rows[2].original_amount_agorot == -1320 and rows[2].original_currency == "USD"
    )
    assert (rows[3].installment_no, rows[3].installments_total) == (2, 3)
    assert rows[4].status == "pending"


def test_credentials_validation() -> None:
    assert credentials.validate("max", {"username": " u ", "password": "p"}) == {
        "username": "u",
        "password": "p",
    }
    for company, creds in [
        ("hapoalim", {"username": "u", "password": "p"}),
        ("max", {"username": "u"}),
        ("max", {"username": "u", "password": "p", "otpLongTermToken": "x"}),
        ("isracard", {**ISRACARD, "card6Digits": "12"}),
    ]:
        with pytest.raises(credentials.CredentialError):
            credentials.validate(company, creds)


async def test_credentials_are_encrypted(db, user, master_key) -> None:
    # "!" and "#" are outside the base64 alphabet, so the password can't appear in a token by chance.
    creds = {**ISRACARD, "password": "S3cr3t!Pass#word"}
    await credentials.save(db, user.id, "isracard", creds)
    await db.commit()
    blob = await db.scalar(select(SecretVault.ciphertext))
    assert blob.startswith(b"gAAAAA")  # Fernet token
    assert b"S3cr3t!Pass#word" not in blob and b"Pass#" not in blob
    assert await credentials.load(db, user.id, "isracard") == creds
    await credentials.save(db, user.id, "isracard", {**ISRACARD, "password": "new"})
    assert (await credentials.load(db, user.id, "isracard"))["password"] == "new"
    await credentials.remove(db, user.id, "isracard")
    assert await credentials.load(db, user.id, "isracard") is None


def scraper(responses: list[dict], seen: list[dict]) -> httpx.AsyncClient:
    def handle(request: httpx.Request) -> httpx.Response:
        seen.append(json.loads(request.content))
        body = responses.pop(0)
        return httpx.Response(200, json=body) if body is not None else httpx.Response(502)

    return httpx.AsyncClient(transport=httpx.MockTransport(handle))


async def test_sync_first_then_incremental(db, user, master_key) -> None:
    await credentials.save(db, user.id, "isracard", ISRACARD)
    await db.commit()
    seen: list[dict] = []
    client = scraper([payload(t(-100), t(-200)), payload(t(-100), t(-200), t(-300))], seen)

    run, stats = await sync_company(db, user.id, "isracard", client, today=date(2026, 12, 5))
    assert run.status == "ok" and stats.imported == 2
    assert seen[0]["startDate"] == "2025-12-05" and seen[0]["credentials"] == ISRACARD
    acct = await db.scalar(select(Account))
    assert acct.scrape_enabled and acct.last_synced_at is not None and acct.institution == "isracard"

    run, stats = await sync_company(db, user.id, "isracard", client, today=date(2026, 12, 5))
    assert seen[1]["startDate"] == "2026-10-21"
    assert stats.imported == 1 and run.rows_skipped == 2
    assert await db.scalar(select(func.count()).select_from(Transaction)) == 3


async def test_sync_otp_and_failures(db, user, master_key) -> None:
    await credentials.save(db, user.id, "max", {"username": "u", "password": "p"})
    await db.commit()
    seen: list[dict] = []
    client = scraper(
        [{"status": "skipped_otp_required"}, {"status": "failed", "errorType": "INVALID_PASSWORD"}, None],
        seen,
    )
    statuses = []
    for _ in range(3):
        run, _ = await sync_company(db, user.id, "max", client)
        statuses.append((run.status, run.error))
    assert statuses == [
        ("skipped_otp_required", None),
        ("failed", "INVALID_PASSWORD"),
        ("failed", "SCRAPER_UNREACHABLE"),
    ]
    # Never completed → the next run still asks for 12 months.
    assert await db.scalar(select(func.count()).select_from(ScraperRun)) == 3
    # The OTP skip queued a WhatsApp note asking for a manual upload.
    note = await db.scalar(select(OutboundMessage))
    assert note.template == "sync_needs_upload" and "מקס" in note.payload


async def test_sync_all_and_missing_credentials(db, user, master_key) -> None:
    seen: list[dict] = []
    assert await sync_company(db, user.id, "amex", scraper([], seen)) == (None, None)
    await credentials.save(db, user.id, "amex", ISRACARD)
    await db.commit()
    runs = await sync_all(db, scraper([payload(t(-5))], seen))
    assert [r.status for r in runs] == ["ok"] and seen[0]["company"] == "amex"
