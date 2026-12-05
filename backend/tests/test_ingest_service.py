from datetime import date
from pathlib import Path

from sqlalchemy import func, select

from app.ingest.base import CardTotal, ParseResult, RawTransaction
from app.ingest.registry import parse_file
from app.ingest.service import history_start, ingest, reconcile
from app.models.finance import Account, CardDebit, Transaction

FIXTURES = Path(__file__).parent / "fixtures" / "ingest"


def txn(amount: int, day: int, status: str = "posted", desc: str = "שופרסל דיל", **kw) -> RawTransaction:
    return RawTransaction(
        source=kw.pop("source", "isracard"),
        account_ref=kw.pop("account_ref", "1111"),
        txn_date=date(2026, 11, day),
        amount_agorot=amount,
        description=desc,
        status=status,
        **kw,
    )


async def count(db, *where) -> int:
    return await db.scalar(select(func.count()).select_from(Transaction).where(*where))


async def test_reimport_same_file_adds_nothing(db, user) -> None:
    result = parse_file(FIXTURES / "isracard.xlsx")
    first = await ingest(db, user.id, result)
    await db.commit()
    assert first.imported == len(result.transactions) and first.skipped == 0
    again = await ingest(db, user.id, parse_file(FIXTURES / "isracard.xlsx"))
    await db.commit()
    assert again.imported == 0 and again.skipped == len(result.transactions)
    assert await count(db) == len(result.transactions)


async def test_identical_rows_in_one_batch_are_kept(db, user) -> None:
    batch = ParseResult("isracard", [txn(-1500, 3, desc="ארומה"), txn(-1500, 3, desc="ארומה")])
    assert (await ingest(db, user.id, batch)).imported == 2
    assert (await ingest(db, user.id, batch)).imported == 0


async def test_pending_replaced_by_posted(db, user) -> None:
    await ingest(db, user.id, ParseResult("isracard", [txn(-4500, 1, "pending")]))
    stats = await ingest(db, user.id, ParseResult("isracard", [txn(-4500, 3, desc="שופרסל דיל סניף 12")]))
    await db.commit()
    assert stats.pending_replaced == 1 and stats.imported == 1
    assert await count(db, Transaction.status == "pending") == 0
    assert await count(db) == 1


async def test_pending_dropped_when_missing_from_snapshot(db, user) -> None:
    await ingest(db, user.id, ParseResult("isracard", [txn(-100, 1, "pending", desc="א")]))
    stats = await ingest(db, user.id, ParseResult("isracard", [txn(-200, 2, "pending", desc="ב")]))
    assert stats.pending_replaced == 1
    assert await count(db, Transaction.status == "pending") == 1


async def test_scraper_and_upload_do_not_double_count(db, user) -> None:
    """The same charge from a file and from the scraper has different text; match on date+amount."""
    from app.models.finance import ScraperRun, Upload

    upload = Upload(user_id=user.id, filename="x.xlsx", sha256="0" * 64)
    db.add(upload)
    await db.flush()
    await ingest(db, user.id, ParseResult("isracard", [txn(-9990, 5, desc="סלקום")]), upload_id=upload.id)
    run = ScraperRun(user_id=user.id, company="isracard", status="running", started_at=date(2026, 11, 6))
    db.add(run)
    await db.flush()
    stats = await ingest(
        db, user.id, ParseResult("isracard", [txn(-9990, 5, desc="CELLCOM")]), scraper_run_id=run.id
    )
    assert stats.imported == 0 and stats.skipped == 1


async def test_accounts_and_card_totals_and_reconcile(db, user) -> None:
    bank = parse_file(FIXTURES / "hapoalim.pdf")
    await ingest(db, user.id, bank)
    acct = await db.scalar(select(Account).where(Account.institution == "hapoalim"))
    assert acct.kind == "bank" and acct.ref.startswith("acct-")

    charge = date(2026, 12, 2)
    cards = ParseResult(
        "isracard",
        [
            txn(-1000, 3, charge_date=charge, account_ref="4444"),
            txn(-790, 4, charge_date=charge, account_ref="4444", desc="פז"),
        ],
        card_totals=[CardTotal(charge, "ויזה", "4444", 1790), CardTotal(charge, "מאסטרקארד", "3333", 11200)],
    )
    stats = await ingest(db, user.id, cards)
    assert stats.card_totals == 2
    # Upsert: the same totals again do not duplicate rows.
    await ingest(db, user.id, cards)
    assert await db.scalar(select(func.count()).select_from(CardDebit)) == 2

    mismatches = await reconcile(db, user.id)
    assert [(m.card_last4, m.missing_agorot) for m in mismatches] == [("3333", 11200)]


def test_history_start() -> None:
    today = date(2026, 12, 5)
    assert history_start(today, first_run=True) == date(2025, 12, 5)
    assert history_start(today, first_run=False) == date(2026, 10, 21)


async def test_parallel_imports_for_one_user(db, user, _schema) -> None:
    """Two worker jobs importing for the same user at once (seen in the e2e run): no unique-key race."""
    import asyncio

    from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

    from app.jobs.finance import after_ingest

    engine = create_async_engine(_schema)
    maker = async_sessionmaker(engine, expire_on_commit=False)

    async def job(ref: str) -> int:
        async with maker() as s:
            batch = ParseResult(
                "max",
                [txn(-1000 * i, i, desc="סופר חדש", account_ref=ref, source="max") for i in range(1, 6)],
            )
            stats = await ingest(s, user.id, batch)
            await s.commit()
            await after_ingest(s, user.id, stats.new_transaction_ids)
            return stats.imported

    assert await asyncio.gather(job("1111"), job("2222")) == [5, 5]
    await engine.dispose()
    assert await count(db) == 10
    assert await db.scalar(select(func.count(Transaction.merchant_id.distinct()))) == 1
