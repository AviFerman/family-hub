"""anomaly: flag unusual charges among newly imported transactions. Pure statistics — no AI.

* ``high_amount`` — robust z-score (median / MAD) against the same merchant's last 12 months, falling
  back to the category, then to all spending; only above the owner's ₪ floor. **WhatsApp alert.**
* ``duplicate`` — same card, merchant and amount within a day (not installments).        Inbox only.
* ``foreign``   — a foreign-currency charge at a merchant never seen before.               Inbox only.
* ``new_merchant`` — first charge ever at a merchant, ₪100 or more.                        Inbox only.
* ``price_increase`` — a steady recurring charge (subscription) that went up.              Inbox only.

Explanations are Hebrew templates (instant, free, and no data leaves the server).
"""

from __future__ import annotations

import statistics
from dataclasses import dataclass
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.finance import Anomaly, Transaction, UserSettings

Z_THRESHOLD = 3.5
MIN_MERCHANT_HISTORY = 5
MIN_CATEGORY_HISTORY = 10
MIN_OVERALL_HISTORY = 20
NEW_MERCHANT_MIN_AGOROT = 10_000
PRICE_RISE_MIN_RATIO = 1.05
PRICE_RISE_MIN_AGOROT = 300
DEFAULT_FLOOR_AGOROT = 30_000
NOTIFY_KINDS = {"high_amount"}


@dataclass
class Finding:
    transaction_id: int
    kind: str
    score: float
    explanation_he: str

    @property
    def notify(self) -> bool:
        return self.kind in NOTIFY_KINDS


def ils(agorot: int) -> str:
    return f"₪{agorot / 100:,.2f}".replace(".00", "")


def robust_z(x: float, history: list[int]) -> tuple[float, float]:
    """(z, median). MAD is floored so a perfectly steady history doesn't make every change 'infinite'."""
    med = statistics.median(history)
    mad = statistics.median(abs(h - med) for h in history)
    mad = max(mad, 0.05 * med, 500)
    return 0.6745 * (x - med) / mad, med


def _spend(t: Transaction) -> int:
    return -t.amount_agorot


async def detect(db: AsyncSession, user_id: int, transaction_ids: list[int]) -> list[Finding]:
    """Check the given new transactions against the user's history and store findings. Caller commits."""
    if not transaction_ids:
        return []
    settings = await db.get(UserSettings, user_id)
    floor = settings.high_amount_floor_agorot if settings else DEFAULT_FLOOR_AGOROT

    new = list(
        await db.scalars(
            select(Transaction).where(
                Transaction.id.in_(transaction_ids),
                Transaction.user_id == user_id,
                Transaction.status == "posted",
                Transaction.kind == "expense",
                Transaction.amount_agorot < 0,
            )
        )
    )
    if not new:
        return []
    oldest = min(t.txn_date for t in new) - timedelta(days=366)
    history = list(
        await db.scalars(
            select(Transaction)
            .where(
                Transaction.user_id == user_id,
                Transaction.status == "posted",
                Transaction.kind == "expense",
                Transaction.amount_agorot < 0,
                Transaction.txn_date >= oldest,
            )
            .order_by(Transaction.txn_date, Transaction.id)
        )
    )

    findings: list[Finding] = []
    for t in new:
        before = [
            h
            for h in history
            if h.id != t.id
            and (h.txn_date, h.id) < (t.txn_date, t.id)
            and h.txn_date >= t.txn_date - timedelta(days=366)
        ]
        same_merchant = [h for h in before if t.merchant_id is not None and h.merchant_id == t.merchant_id]
        x = _spend(t)

        # high_amount
        if x >= floor:
            pools = [
                (same_merchant, MIN_MERCHANT_HISTORY, "בבית העסק הזה"),
                (
                    [h for h in before if t.category_id is not None and h.category_id == t.category_id],
                    MIN_CATEGORY_HISTORY,
                    "בקטגוריה הזו",
                ),
                (before, MIN_OVERALL_HISTORY, "בהוצאות שלך"),
            ]
            for pool, minimum, where in pools:
                if len(pool) >= minimum:
                    z, med = robust_z(x, [_spend(h) for h in pool])
                    if z >= Z_THRESHOLD and x >= 2 * med:
                        findings.append(
                            Finding(
                                t.id,
                                "high_amount",
                                round(z, 2),
                                f"חיוב של {ils(x)} ב{t.description} — פי {x / med:.1f} מהרגיל {where} "
                                f"(בדרך כלל {ils(int(med))}).",
                            )
                        )
                    break

        # duplicate
        if t.installments_total is None:
            twin = next(
                (
                    h
                    for h in history
                    if h.id != t.id
                    and h.account_id == t.account_id
                    and h.amount_agorot == t.amount_agorot
                    and h.description == t.description
                    and h.installments_total is None
                    and abs((h.txn_date - t.txn_date).days) <= 1
                    and h.id < t.id
                ),
                None,
            )
            if twin is not None:
                findings.append(
                    Finding(
                        t.id,
                        "duplicate",
                        1.0,
                        f"ייתכן חיוב כפול: {ils(x)} ב{t.description} פעמיים באותו יום.",
                    )
                )

        first_time = not same_merchant
        if first_time and t.is_foreign:
            cur = t.original_currency or ""
            findings.append(
                Finding(t.id, "foreign", 1.0, f"חיוב ראשון במטבע חוץ ({cur}) ב{t.description}: {ils(x)}.")
            )
        elif first_time and x >= NEW_MERCHANT_MIN_AGOROT:
            findings.append(Finding(t.id, "new_merchant", 1.0, f"בית עסק חדש: {t.description}, {ils(x)}."))

        # price_increase: ≥2 earlier charges in different months, all within 2% of each other.
        if len(same_merchant) >= 2:
            last = same_merchant[-2:]
            months = {(h.txn_date.year, h.txn_date.month) for h in last}
            amounts = [_spend(h) for h in last]
            steady = max(amounts) <= min(amounts) * 1.02
            prev = amounts[-1]
            if (
                len(months) == 2
                and steady
                and (t.txn_date.year, t.txn_date.month) not in months
                and x >= prev * PRICE_RISE_MIN_RATIO
                and x - prev >= PRICE_RISE_MIN_AGOROT
            ):
                pct = (x / prev - 1) * 100
                findings.append(
                    Finding(
                        t.id,
                        "price_increase",
                        round(pct, 1),
                        f"המחיר ב{t.description} עלה מ-{ils(prev)} ל-{ils(x)} (+{pct:.0f}%).",
                    )
                )

    for f in findings:
        await db.execute(
            pg_insert(Anomaly)
            .values(
                user_id=user_id,
                transaction_id=f.transaction_id,
                kind=f.kind,
                score=f.score,
                explanation_he=f.explanation_he,
                status="open",
                notify=f.notify,
            )
            .on_conflict_do_nothing(index_elements=["transaction_id", "kind"])
        )
    await db.flush()
    return findings
