from datetime import date

import pytest
from sqlalchemy import select

from app.agents.anomaly import detect
from app.agents.categorizer import categorize
from app.ingest.base import CardTotal, ParseResult, RawTransaction
from app.ingest.service import ingest
from app.models.finance import Category

pytestmark = pytest.mark.usefixtures("finance_on")


async def seed(db, user) -> list[int]:
    rows = [
        RawTransaction("max", "2222", date(2026, 10, 5), -40000, "שופרסל דיל", charge_date=date(2026, 11, 2)),
        RawTransaction("max", "2222", date(2026, 11, 3), -12000, "שופרסל דיל", charge_date=date(2026, 12, 2)),
        RawTransaction("max", "2222", date(2026, 11, 4), -5000, "ארומה", charge_date=date(2026, 12, 2)),
        RawTransaction(
            "max", "2222", date(2026, 11, 6), 2000, "ארומה", kind="refund", charge_date=date(2026, 12, 2)
        ),
        RawTransaction("hapoalim", "acct-1", date(2026, 11, 2), -40000, "מקס איט", kind="card_settlement"),
        RawTransaction("max", "2222", date(2026, 11, 9), -99000, "חנות חדשה"),
    ]
    stats = await ingest(
        db,
        user.id,
        ParseResult("max", rows, card_totals=[CardTotal(date(2026, 12, 2), "מקס", "2222", 20000)]),
    )
    await categorize(db, user.id, use_ai=False)
    await detect(db, user.id, stats.new_transaction_ids)
    await db.commit()
    return stats.new_transaction_ids


async def test_requires_login(api) -> None:
    for path in ["summary", "transactions", "anomalies", "insights", "categories"]:
        assert (await api.get(f"/api/finance/{path}")).status_code == 401


async def test_summary(logged_in, db, user) -> None:
    await seed(db, user)
    s = (await logged_in.get("/api/finance/summary", params={"month": "2026-11"})).json()
    # 120 + 50 - 20 + 990 = 1140 ₪; the card settlement on the bank is not spending.
    assert s["total_agorot"] == 114000
    assert s["avg_12m_agorot"] == 40000
    assert s["trend"][-1] == {"month": "2026-11", "agorot": 114000} and len(s["trend"]) == 13
    names = {c["name"]: c["agorot"] for c in s["by_category"]}
    assert names["מזון וסופר"] == 12000 and names["מסעדות ובתי קפה"] == 3000
    assert s["open_anomalies"] == 2  # first-ever charges at שופרסל (Oct) and חנות חדשה
    # Bank says ₪200 for Max on 2.12; transactions with that charge date add up to ₪150.
    assert s["missing_data"] == [
        {"card_last4": "2222", "card_label": "מקס", "charge_date": "2026-12-02", "missing_agorot": 5000}
    ]
    assert (await logged_in.get("/api/finance/summary", params={"month": "bad"})).status_code == 422


async def test_transactions_filter_and_recategorize(logged_in, db, user) -> None:
    await seed(db, user)
    r = (await logged_in.get("/api/finance/transactions", params={"month": "2026-11", "q": "ארומה"})).json()
    assert r["total"] == 2 and r["items"][0]["category"] == "מסעדות ובתי קפה"
    unc = (
        await logged_in.get("/api/finance/transactions", params={"month": "2026-11", "uncategorized": True})
    ).json()
    assert [i["description"] for i in unc["items"]] == ["חנות חדשה"]

    home = await db.scalar(select(Category.id).where(Category.name_he == "בית"))
    tid = unc["items"][0]["id"]
    r = await logged_in.patch(f"/api/finance/transactions/{tid}", json={"category_id": home})
    assert r.json() == {"changed": 1}
    assert (
        await logged_in.patch(f"/api/finance/transactions/{tid}", json={"category_id": 999})
    ).status_code == 422
    assert (
        await logged_in.patch("/api/finance/transactions/99999", json={"category_id": home})
    ).status_code == 404
    cats = (await logged_in.get("/api/finance/categories")).json()
    assert len(cats) == 16


async def test_anomaly_inbox(logged_in, db, user) -> None:
    await seed(db, user)
    items = (await logged_in.get("/api/finance/anomalies")).json()
    assert [(a["kind"], a["description"]) for a in items] == [
        ("new_merchant", "חנות חדשה"),
        ("new_merchant", "שופרסל דיל"),
    ]
    aid = items[0]["id"]
    r = await logged_in.patch(f"/api/finance/anomalies/{aid}", json={"status": "confirmed_ok"})
    assert r.json()["status"] == "confirmed_ok"
    assert len((await logged_in.get("/api/finance/anomalies")).json()) == 1
    assert len((await logged_in.get("/api/finance/anomalies", params={"status": "all"})).json()) == 2
    assert (await logged_in.patch("/api/finance/anomalies/999", json={"status": "open"})).status_code == 404
    assert (await logged_in.get("/api/finance/insights")).json() == []
