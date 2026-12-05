"""Persist parsed transactions: dedup, pending→posted replacement, card-debit totals, reconciliation.

Used by both entry points — file uploads (worker job ``process_upload``) and the card scraper
(``card_sync``) — so the two sources never double-count the same charge.
"""

from __future__ import annotations

import hashlib
from collections import Counter
from dataclasses import dataclass, field
from datetime import date, timedelta

from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.finance.locks import lock_user_finance
from app.ingest.base import ParseResult, RawTransaction
from app.models.finance import Account, CardDebit, Transaction

BANK_SOURCES = {"hapoalim"}
INSTITUTION_LABELS = {
    "isracard": "ישראכרט",
    "amex": "אמריקן אקספרס",
    "max": "מקס",
    "cal": "כאל",
    "hapoalim": "בנק הפועלים",
}
# A pending charge is replaced by the posted one with the same amount within this window.
PENDING_MATCH_DAYS = 7


@dataclass
class IngestStats:
    imported: int = 0
    skipped: int = 0
    pending_replaced: int = 0
    card_totals: int = 0
    new_transaction_ids: list[int] = field(default_factory=list)


@dataclass
class Mismatch:
    card_last4: str
    card_label: str
    charge_date: date
    bank_amount_agorot: int
    transactions_amount_agorot: int

    @property
    def missing_agorot(self) -> int:
        return self.bank_amount_agorot - self.transactions_amount_agorot


async def get_or_create_account(session: AsyncSession, user_id: int, source: str, ref: str) -> Account:
    account = await session.scalar(
        select(Account).where(Account.user_id == user_id, Account.institution == source, Account.ref == ref)
    )
    if account is None:
        kind = "bank" if source in BANK_SOURCES else "card"
        suffix = ref.removeprefix("acct-")
        account = Account(
            user_id=user_id,
            kind=kind,
            institution=source,
            ref=ref,
            label=f"{INSTITUTION_LABELS.get(source, source)} {suffix}",
        )
        session.add(account)
        await session.flush()
    return account


def _unique_keys(rows: list[RawTransaction]) -> list[str]:
    """Identical rows in one batch (two equal coffees on one day) are distinct transactions."""
    seen: Counter[str] = Counter()
    keys = []
    for row in rows:
        key = row.dedup_key
        n = seen[key]
        seen[key] += 1
        keys.append(key if n == 0 else hashlib.sha256(f"{key}#{n}".encode()).hexdigest())
    return keys


async def ingest(
    session: AsyncSession,
    user_id: int,
    result: ParseResult,
    *,
    upload_id: int | None = None,
    scraper_run_id: int | None = None,
) -> IngestStats:
    """Store a parse result. Idempotent: re-importing the same data adds nothing. Caller commits."""
    stats = IngestStats()
    from_scraper = scraper_run_id is not None
    await lock_user_finance(session, user_id)

    by_account: dict[tuple[str, str], list[RawTransaction]] = {}
    for row in result.transactions:
        by_account.setdefault((row.source, row.account_ref), []).append(row)

    for (source, ref), rows in by_account.items():
        account = await get_or_create_account(session, user_id, source, ref)
        keys = _unique_keys(rows)
        existing = set(
            await session.scalars(select(Transaction.dedup_key).where(Transaction.dedup_key.in_(keys)))
        )
        # Posted rows already stored by the *other* origin (scraper vs file) — matched by
        # date + amount + installment, since descriptions and references differ between the two.
        other = Transaction.upload_id if from_scraper else Transaction.scraper_run_id
        other_origin = Counter(
            (r.txn_date, r.amount_agorot, r.installment_no)
            for r in await session.execute(
                select(Transaction.txn_date, Transaction.amount_agorot, Transaction.installment_no).where(
                    Transaction.account_id == account.id,
                    Transaction.status == "posted",
                    other.is_not(None),
                    Transaction.txn_date.in_({r.txn_date for r in rows}),
                )
            )
        )

        posted_rows = [r for r in rows if r.status == "posted"]
        stats.pending_replaced += await _replace_pending(session, account.id, rows, posted_rows)

        for row, key in zip(rows, keys, strict=True):
            fuzzy = (row.txn_date, row.amount_agorot, row.installment_no)
            if key in existing:
                stats.skipped += 1
                continue
            if row.status == "posted" and other_origin[fuzzy] > 0:
                other_origin[fuzzy] -= 1
                stats.skipped += 1
                continue
            txn = Transaction(
                user_id=user_id,
                account_id=account.id,
                txn_date=row.txn_date,
                charge_date=row.charge_date,
                amount_agorot=row.amount_agorot,
                currency=row.currency,
                original_amount_agorot=row.original_amount_agorot,
                original_currency=row.original_currency,
                description=row.description[:255],
                category_hint=row.category_hint,
                installment_no=row.installment_no,
                installments_total=row.installments_total,
                is_foreign=row.is_foreign,
                is_recurring=row.is_recurring,
                status=row.status,
                kind=row.kind,
                reference=row.reference,
                balance_agorot=row.balance_agorot,
                notes=row.notes,
                dedup_key=key,
                upload_id=upload_id,
                scraper_run_id=scraper_run_id,
            )
            session.add(txn)
            await session.flush()
            stats.imported += 1
            stats.new_transaction_ids.append(txn.id)

    for total in result.card_totals:
        stmt = pg_insert(CardDebit).values(
            user_id=user_id,
            card_last4=total.card_last4,
            card_label=total.card_label,
            charge_date=total.charge_date,
            amount_agorot=total.amount_agorot,
        )
        await session.execute(
            stmt.on_conflict_do_update(
                index_elements=["user_id", "card_last4", "charge_date"],
                set_={"amount_agorot": stmt.excluded.amount_agorot, "card_label": stmt.excluded.card_label},
            )
        )
        stats.card_totals += 1
    return stats


async def _replace_pending(
    session: AsyncSession, account_id: int, rows: list[RawTransaction], posted_rows: list[RawTransaction]
) -> int:
    """Drop stored pending charges that this batch shows as posted, or that vanished from the
    latest pending snapshot (card sites list *all* current pending charges each time)."""
    T = Transaction
    stored = (
        await session.execute(
            select(T.id, T.txn_date, T.amount_agorot, T.dedup_key).where(
                T.account_id == account_id, T.status == "pending"
            )
        )
    ).all()
    if not stored:
        return 0
    batch_pending_keys = {r.dedup_key for r in rows if r.status == "pending"}
    latest_pending = max((r.txn_date for r in rows if r.status == "pending"), default=None)
    posted = Counter(r.amount_agorot for r in posted_rows)
    posted_dates: dict[int, list[date]] = {}
    for r in posted_rows:
        posted_dates.setdefault(r.amount_agorot, []).append(r.txn_date)

    doomed = []
    for txn_id, txn_date, amount, key in stored:
        dates = posted_dates.get(amount, [])
        if posted[amount] > 0 and any(abs((d - txn_date).days) <= PENDING_MATCH_DAYS for d in dates):
            posted[amount] -= 1
            doomed.append(txn_id)
        elif latest_pending is not None and txn_date <= latest_pending and key not in batch_pending_keys:
            doomed.append(txn_id)
    if doomed:
        await session.execute(delete(Transaction).where(Transaction.id.in_(doomed)))
    return len(doomed)


async def reconcile(session: AsyncSession, user_id: int, *, tolerance_agorot: int = 100) -> list[Mismatch]:
    """Compare each bank-debited card total with the sum of that card's posted transactions."""
    debits = (await session.scalars(select(CardDebit).where(CardDebit.user_id == user_id))).all()
    out = []
    for d in debits:
        total = await session.scalar(
            select(func.coalesce(func.sum(Transaction.amount_agorot), 0))
            .join(Account, Account.id == Transaction.account_id)
            .where(
                Transaction.user_id == user_id,
                Account.kind == "card",
                Account.ref == d.card_last4,
                Transaction.status == "posted",
                Transaction.charge_date == d.charge_date,
            )
        )
        txn_amount = -int(total)  # card rows are negative (outflow); the bank debit is a positive total
        if abs(d.amount_agorot - txn_amount) > tolerance_agorot:
            out.append(Mismatch(d.card_last4, d.card_label, d.charge_date, d.amount_agorot, txn_amount))
    return out


def history_start(today: date, first_run: bool) -> date:
    """Scrape window: 12 months on the first sync, then 45 days (overlap catches late postings)."""
    return today - (timedelta(days=365) if first_run else timedelta(days=45))
