import json
from datetime import date
from types import SimpleNamespace

import pytest
from pydantic import SecretStr
from sqlalchemy import select

from app.agents.categorizer import categorize
from app.agents.finance_insights import FinanceInsightsAgent, add_months, build_summary, generate, week_period
from app.config import get_settings
from app.ingest.base import ParseResult, RawTransaction
from app.ingest.service import ingest
from app.models.finance import Insight


class FakeSonnet:
    def __init__(self) -> None:
        self.calls: list[dict] = []
        self.beta = SimpleNamespace(messages=self)

    async def create(self, **kwargs):
        self.calls.append(kwargs)
        body = {
            "tips": [
                {"title": "בטלו מנוי", "body": "נטפליקס עולה ₪50 בחודש.", "monthly_saving_ils": 50},
                {"title": "עמלות בנק", "body": "בקשו פטור מעמלות.", "monthly_saving_ils": None},
                {"title": "סופר זול", "body": "נסו רמי לוי.", "monthly_saving_ils": 200},
            ]
        }
        return SimpleNamespace(
            stop_reason="end_turn",
            content=[SimpleNamespace(type="text", text=json.dumps(body, ensure_ascii=False))],
            usage=SimpleNamespace(input_tokens=2000, output_tokens=400),
        )


async def seed(db, user) -> None:
    rows = []
    for m in range(1, 5):
        d = date(2026, 7 + m - 1, 10)
        rows += [
            RawTransaction("max", "2222", d, -4990, "NETFLIX.COM"),
            RawTransaction("max", "2222", d, -120000 - m * 1000, "שופרסל דיל"),
            RawTransaction("hapoalim", "acct-1", d, -1500, "בנהפ בקרה ותשל", kind="fee"),
            RawTransaction("hapoalim", "acct-1", d, -250000, "ישראכרט", kind="card_settlement"),
        ]
    await ingest(db, user.id, ParseResult("max", rows))
    await categorize(db, user.id, use_ai=False)


def test_helpers() -> None:
    assert add_months(date(2026, 1, 15), -2) == date(2025, 11, 1)
    assert week_period(date(2026, 12, 6)) == "2026-W49"


async def test_summary(db, user) -> None:
    await seed(db, user)
    s = await build_summary(db, user.id, date(2026, 11, 3))
    assert s.months == ["2026-07", "2026-08", "2026-09", "2026-10"]
    assert s.by_category["מזון וסופר"]["2026-10"] == 1240
    assert s.bank_fees["2026-08"] == 15
    assert {"merchant": "NETFLIX.COM", "monthly_ils": 49} in s.recurring
    assert all(m["merchant"] != "ישראכרט" for m in s.top_merchants)  # settlements aren't spending


async def test_generate_once_per_week(db, user, monkeypatch) -> None:
    monkeypatch.setattr(get_settings(), "anthropic_api_key", SecretStr("test"))
    await seed(db, user)
    fake = FakeSonnet()
    tips = await generate(db, user.id, date(2026, 11, 3), FinanceInsightsAgent(client=fake))
    assert len(tips) == 3 and "חיסכון משוער: ₪50" in tips[0].body_he
    assert fake.calls[0]["model"] == "claude-sonnet-5-5"
    assert "NETFLIX.COM" in fake.calls[0]["messages"][0]["content"]
    assert await generate(db, user.id, date(2026, 11, 4), FinanceInsightsAgent(client=fake)) == []
    assert len(fake.calls) == 1
    assert len(list(await db.scalars(select(Insight)))) == 3


@pytest.mark.parametrize("key", [None])
async def test_no_key_no_call(db, user, monkeypatch, key) -> None:
    monkeypatch.setattr(get_settings(), "anthropic_api_key", key)
    await seed(db, user)
    assert await generate(db, user.id, date(2026, 11, 3)) == []
