from datetime import date, timedelta

from sqlalchemy import select

from app.agents.anomaly import detect, robust_z
from app.agents.categorizer import categorize
from app.ingest.base import ParseResult, RawTransaction
from app.ingest.service import ingest
from app.models.finance import Anomaly, UserSettings


def raw(desc: str, d: date, amount_ils: float, **kw) -> RawTransaction:
    return RawTransaction("isracard", "1111", d, -round(amount_ils * 100), desc, **kw)


async def load(db, user, rows) -> list[int]:
    stats = await ingest(db, user.id, ParseResult("isracard", rows))
    await categorize(db, user.id, use_ai=False)
    return stats.new_transaction_ids


def grocery_year(start: date = date(2025, 12, 1)) -> list[RawTransaction]:
    """Weekly groceries ₪350–₪450 for 12 months."""
    return [raw("שופרסל דיל", start + timedelta(days=7 * i), 350 + (i * 37) % 100) for i in range(52)]


def test_robust_z_steady_history() -> None:
    z, med = robust_z(10_000, [5_000] * 10)
    assert med == 5_000 and z > 3.5


async def test_high_amount_flagged_and_normal_not(db, user) -> None:
    await load(db, user, grocery_year())
    ids = await load(
        db, user, [raw("שופרסל דיל", date(2026, 12, 2), 1600), raw("שופרסל דיל", date(2026, 12, 3), 420)]
    )
    findings = await detect(db, user.id, ids)
    assert [(f.kind, f.notify) for f in findings] == [("high_amount", True)]
    assert "פי 4" in findings[0].explanation_he
    stored = await db.scalar(select(Anomaly))
    assert stored.notify and stored.status == "open"
    # Running again stores nothing new.
    await detect(db, user.id, ids)
    assert len(list(await db.scalars(select(Anomaly)))) == 1


async def test_floor_suppresses_small_spikes(db, user) -> None:
    db.add(UserSettings(user_id=user.id, high_amount_floor_agorot=200_000))
    await load(db, user, grocery_year())
    ids = await load(db, user, [raw("שופרסל דיל", date(2026, 12, 2), 1600)])
    assert await detect(db, user.id, ids) == []


async def test_category_fallback(db, user) -> None:
    # Many different supermarkets, one charge each → per-merchant history is too short, category decides.
    rows = [
        raw(f"רמי לוי סניף {i}", date(2026, 1, 1) + timedelta(days=9 * i), 300 + i * 5) for i in range(30)
    ]
    await load(db, user, rows)
    ids = await load(db, user, [raw("ויקטורי", date(2026, 12, 2), 2500)])
    assert sorted(f.kind for f in await detect(db, user.id, ids)) == ["high_amount", "new_merchant"]


async def test_duplicate_new_merchant_foreign(db, user) -> None:
    await load(db, user, [raw("ארומה", date(2026, 11, 1), 30)])
    ids = await load(
        db,
        user,
        [
            raw("ארומה", date(2026, 11, 20), 42),
            raw("ארומה", date(2026, 11, 20), 42),
            raw("חנות כלי עבודה", date(2026, 11, 21), 250),
            raw("AMAZON MKTPLACE", date(2026, 11, 22), 90, is_foreign=True, original_currency="USD"),
            raw("קיוסק השכונה", date(2026, 11, 23), 15),
        ],
    )
    kinds = sorted(f.kind for f in await detect(db, user.id, ids))
    assert kinds == ["duplicate", "foreign", "new_merchant"]
    assert all(not a.notify for a in await db.scalars(select(Anomaly)))


async def test_price_increase(db, user) -> None:
    await load(
        db, user, [raw("NETFLIX.COM", date(2026, 9, 5), 49.9), raw("NETFLIX.COM", date(2026, 10, 5), 49.9)]
    )
    ids = await load(db, user, [raw("NETFLIX.COM", date(2026, 11, 5), 59.9)])
    findings = await detect(db, user.id, ids)
    assert [f.kind for f in findings] == ["price_increase"] and "+20%" in findings[0].explanation_he


async def test_ignores_refunds_pending_and_empty(db, user) -> None:
    assert await detect(db, user.id, []) == []
    ids = await load(
        db,
        user,
        [
            RawTransaction("isracard", "1111", date(2026, 11, 1), 500_000, "החזר"),
            raw("משהו", date(2026, 11, 2), 9000, status="pending"),
        ],
    )
    assert await detect(db, user.id, ids) == []
