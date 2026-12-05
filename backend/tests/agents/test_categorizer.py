import json
from datetime import date
from types import SimpleNamespace

import pytest
from pydantic import SecretStr
from sqlalchemy import func, select

from app.agents.categorizer import CategorizerAgent, categorize, correct_category, normalize_merchant
from app.config import get_settings
from app.ingest.base import ParseResult, RawTransaction
from app.ingest.service import ingest
from app.models import AgentRun
from app.models.finance import Category, Merchant, MerchantRule, Transaction


class FakeClaude:
    """Answers every item with the same category and counts the merchants it was shown."""

    def __init__(self, category: str = "פנאי") -> None:
        self.category = category
        self.seen: list[str] = []
        self.messages = self

    async def create(self, **kwargs):
        text = kwargs["messages"][0]["content"]
        items = [line for line in text.split("Items:\n", 1)[1].splitlines() if line]
        self.seen += [line.split(". ", 1)[1] for line in items]
        body = {"items": [{"i": i, "category": self.category} for i in range(len(items))]}
        return SimpleNamespace(
            stop_reason="end_turn",
            content=[SimpleNamespace(type="text", text=json.dumps(body, ensure_ascii=False))],
            usage=SimpleNamespace(input_tokens=500, output_tokens=50),
        )


def raw(desc: str, day: int = 1, amount: int = -5000, **kw) -> RawTransaction:
    return RawTransaction("max", "2222", date(2026, 11, day), amount, desc, **kw)


async def add(db, user, *rows) -> None:
    await ingest(db, user.id, ParseResult("max", list(rows)))


async def category_of(db, desc: str) -> str | None:
    t = await db.scalar(select(Transaction).where(Transaction.description == desc))
    return (await db.get(Category, t.category_id)).name_he if t.category_id else None


@pytest.fixture
def api_key(monkeypatch):
    monkeypatch.setattr(get_settings(), "anthropic_api_key", SecretStr("test"))


def test_normalize_merchant() -> None:
    assert normalize_merchant('שופרסל דיל סניף 123 ת"א') == "שופרסל דיל"
    assert normalize_merchant("PAYPAL *NETFLIX 4029357733") == "paypal *netflix"


async def test_known_hint_and_ai_once(db, user, api_key) -> None:
    await add(
        db,
        user,
        raw("שופרסל דיל סניף 12"),
        raw("סונול כפר סבא", 2),
        raw("חנות הספרים של משה", 3, category_hint="ספרים ופנאי"),
        raw("ביטון אדריכלות", 4),
        raw("ביטון אדריכלות", 5, amount=-7000),
    )
    fake = FakeClaude("בית")
    stats = await categorize(db, user.id, CategorizerAgent(client=fake))
    assert await category_of(db, "שופרסל דיל סניף 12") == "מזון וסופר"
    assert await category_of(db, "סונול כפר סבא") == "דלק ותחבורה"
    assert await category_of(db, "חנות הספרים של משה") == "פנאי"
    assert await category_of(db, "ביטון אדריכלות") == "בית"  # not "העברות": "ביט" is a whole word only
    assert fake.seen == ["ביטון אדריכלות"] and stats.sent_to_ai == 1 and stats.by_ai == 2
    assert await db.scalar(select(func.count()).select_from(AgentRun)) == 1

    # A new charge at the same merchant uses the cache — Claude is not asked again.
    await add(db, user, raw("ביטון אדריכלות", 9, amount=-100))
    stats = await categorize(db, user.id, CategorizerAgent(client=fake))
    assert stats.by_merchant == 1 and fake.seen == ["ביטון אדריכלות"]


async def test_without_api_key_leaves_unknown(db, user, monkeypatch) -> None:
    monkeypatch.setattr(get_settings(), "anthropic_api_key", None)
    await add(db, user, raw("משהו לא מוכר"))
    stats = await categorize(db, user.id)
    assert stats.left == 1 and await category_of(db, "משהו לא מוכר") is None


async def test_budget_exhausted_skips_ai(db, user, api_key, monkeypatch) -> None:
    monkeypatch.setattr(get_settings(), "ai_monthly_budget_usd", 0.0)
    await add(db, user, raw("משהו לא מוכר"))
    fake = FakeClaude()
    stats = await categorize(db, user.id, CategorizerAgent(client=fake))
    assert stats.left == 1 and fake.seen == []
    run = await db.scalar(select(AgentRun))
    assert run.status == "skipped" and run.error == "BudgetExceededError"


async def test_card_settlements_are_not_categorized(db, user) -> None:
    await add(db, user, raw("ישראכרט", kind="card_settlement"), raw("העברה לחשבון", 2, kind="transfer"))
    await categorize(db, user.id, use_ai=False)
    assert await category_of(db, "ישראכרט") is None
    assert await category_of(db, "העברה לחשבון") == "העברות"


async def test_owner_correction_becomes_rule(db, user) -> None:
    await add(db, user, raw("ארומה תל אביב"), raw("ארומה תל אביב", 2, amount=-3000))
    await categorize(db, user.id, use_ai=False)
    t = await db.scalar(select(Transaction).limit(1))
    home = await db.scalar(select(Category.id).where(Category.name_he == "בית"))
    assert await correct_category(db, user.id, t, home) == 2
    rule = await db.scalar(select(MerchantRule))
    assert rule.pattern == "ארומה תל אביב" and rule.category_id == home
    assert (await db.scalar(select(Merchant))).category_source == "user"
    # Correcting again updates the rule instead of adding another.
    await correct_category(db, user.id, t, home)
    assert await db.scalar(select(func.count()).select_from(MerchantRule)) == 1
