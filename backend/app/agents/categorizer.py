"""categorizer: assign a category to each new transaction.

Order (cheapest first): owner rules → known Israeli merchants → the card company's own category hint →
Claude Haiku, in batches, for merchants still unknown. The decision is cached on ``merchants``, so each
merchant is sent to Claude at most once; an owner correction becomes a ``merchant_rule``.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.base import AgentRefusedError, BaseAgent, BudgetExceededError
from app.config import get_settings
from app.finance.locks import lock_user_finance
from app.models.finance import Category, Merchant, MerchantRule, Transaction

# Transactions that are spending (or money moved) and so need a category. Card settlements on the
# bank statement are not spending (the card rows are) — counting both would double the total.
CATEGORIZED_KINDS = ("expense", "refund", "transfer")
AI_BATCH = 80

# (keyword, category). Checked in order — put the more specific keyword first.
KNOWN: list[tuple[str, str]] = [
    ("ביטוח לאומי", "ממשלה ומיסים"),
    ("מס הכנסה", "ממשלה ומיסים"),
    ("רשות המסים", "ממשלה ומיסים"),
    ("ארנונה", "ממשלה ומיסים"),
    ("עירית", "ממשלה ומיסים"),
    ("עיריית", "ממשלה ומיסים"),
    ("משרד הרישוי", "רכב"),
    ("שופרסל", "מזון וסופר"),
    ("רמי לוי", "מזון וסופר"),
    ("ויקטורי", "מזון וסופר"),
    ("יוחננוף", "מזון וסופר"),
    ("אושר עד", "מזון וסופר"),
    ("טיב טעם", "מזון וסופר"),
    ("יינות ביתן", "מזון וסופר"),
    ("מגה בעיר", "מזון וסופר"),
    ("חצי חינם", "מזון וסופר"),
    ("קרפור", "מזון וסופר"),
    ("am:pm", "מזון וסופר"),
    ("סונול", "דלק ותחבורה"),
    ("דור אלון", "דלק ותחבורה"),
    (" פז ", "דלק ותחבורה"),
    (" דלק ", "דלק ותחבורה"),
    (" ten ", "דלק ותחבורה"),
    ("yellow", "דלק ותחבורה"),
    ("רב-קו", "דלק ותחבורה"),
    ("רב קו", "דלק ותחבורה"),
    ("רכבת ישראל", "דלק ותחבורה"),
    ("gett", "דלק ותחבורה"),
    ("pango", "דלק ותחבורה"),
    ("פנגו", "דלק ותחבורה"),
    ("cellopark", "דלק ותחבורה"),
    ("סלופארק", "דלק ותחבורה"),
    ("כביש 6", "דלק ותחבורה"),
    ("חניון", "דלק ותחבורה"),
    ("מוסך", "רכב"),
    ("צמיגי", "רכב"),
    ("חברת החשמל", "חשמל מים וגז"),
    ("חשמל", "חשמל מים וגז"),
    ("סופרגז", "חשמל מים וגז"),
    ("אמישראגז", "חשמל מים וגז"),
    ("פזגז", "חשמל מים וגז"),
    ("תאגיד המים", "חשמל מים וגז"),
    (" מי ", "חשמל מים וגז"),
    ("בזק", "תקשורת"),
    ("פרטנר", "תקשורת"),
    ("סלקום", "תקשורת"),
    ("cellcom", "תקשורת"),
    ("partner", "תקשורת"),
    ("פלאפון", "תקשורת"),
    ("גולן טלקום", "תקשורת"),
    (" הוט ", "תקשורת"),
    (" hot ", "תקשורת"),
    (" yes ", "תקשורת"),
    ("we4g", "תקשורת"),
    ("netflix", "מנויים"),
    ("נטפליקס", "מנויים"),
    ("spotify", "מנויים"),
    ("apple.com", "מנויים"),
    ("google", "מנויים"),
    ("disney", "מנויים"),
    ("youtube", "מנויים"),
    ("amazon prime", "מנויים"),
    ("chatgpt", "מנויים"),
    ("anthropic", "מנויים"),
    ("claude.ai", "מנויים"),
    ("הראל", "ביטוח"),
    ("מגדל", "ביטוח"),
    ("הפניקס", "ביטוח"),
    ("כלל ביטוח", "ביטוח"),
    ("מנורה", "ביטוח"),
    ("איילון", "ביטוח"),
    ("ביטוח ישיר", "ביטוח"),
    ("ביטוח", "ביטוח"),
    ("aig", "ביטוח"),
    ("סופר-פארם", "בריאות"),
    ("סופר פארם", "בריאות"),
    (" be ", "בריאות"),
    ("מכבי", "בריאות"),
    ("כללית", "בריאות"),
    ("מאוחדת", "בריאות"),
    ("לאומית", "בריאות"),
    ("בית מרקחת", "בריאות"),
    ("מרפאת", "בריאות"),
    ("אופטיק", "בריאות"),
    ("wolt", "מסעדות ובתי קפה"),
    ("תן ביס", "מסעדות ובתי קפה"),
    ("10bis", "מסעדות ובתי קפה"),
    ("ארומה", "מסעדות ובתי קפה"),
    ("קפה", "מסעדות ובתי קפה"),
    ("מקדונלד", "מסעדות ובתי קפה"),
    (" פיצה", "מסעדות ובתי קפה"),
    ("מסעדת", "מסעדות ובתי קפה"),
    ("בורגר", "מסעדות ובתי קפה"),
    ("zara", "ביגוד"),
    ("h&m", "ביגוד"),
    ("קסטרו", "ביגוד"),
    ("fox", "ביגוד"),
    ("טרמינל x", "ביגוד"),
    ("terminal x", "ביגוד"),
    ("shein", "ביגוד"),
    ("נעלי", "ביגוד"),
    ("איקאה", "בית"),
    ("ikea", "בית"),
    ("הום סנטר", "בית"),
    (" ace ", "בית"),
    ("ביתילי", "בית"),
    ("שופרסל home", "בית"),
    ("צעצועי", "חינוך וילדים"),
    (" גן ", "חינוך וילדים"),
    ("בית ספר", "חינוך וילדים"),
    ("צהרון", "חינוך וילדים"),
    ("סטימצקי", "פנאי"),
    ("צומת ספרים", "פנאי"),
    ("סינמה", "פנאי"),
    ("יס פלאנט", "פנאי"),
    ("hot cinema", "פנאי"),
    ("הולמס פלייס", "פנאי"),
    (" ביט ", "העברות"),
    (" bit ", "העברות"),
    ("paybox", "העברות"),
    ("פייבוקס", "העברות"),
    ("העברה", "העברות"),
]

# Card-company category hints (Max "קטגוריה", Cal "ענף", scraper "category") → our categories.
HINTS: list[tuple[str, str]] = [
    ("מזון", "מזון וסופר"),
    ("סופרמרקט", "מזון וסופר"),
    ("מסעד", "מסעדות ובתי קפה"),
    ("בתי קפה", "מסעדות ובתי קפה"),
    ("דלק", "דלק ותחבורה"),
    ("תחבורה", "דלק ותחבורה"),
    ("רכב", "רכב"),
    ("חשמל", "חשמל מים וגז"),
    ("תקשורת", "תקשורת"),
    ("ביטוח", "ביטוח"),
    ("רפואה", "בריאות"),
    ("בריאות", "בריאות"),
    ("פארם", "בריאות"),
    ("חינוך", "חינוך וילדים"),
    ("ריהוט", "בית"),
    ("לבית", "בית"),
    ("ביגוד", "ביגוד"),
    ("אופנה", "ביגוד"),
    ("פנאי", "פנאי"),
    ("בילוי", "פנאי"),
    ("תיירות", "פנאי"),
    ("מוסדות", "ממשלה ומיסים"),
    ("עירייה", "ממשלה ומיסים"),
]

SYSTEM_PROMPT = """You categorize Israeli credit-card and bank transaction descriptions for a family budget.
Descriptions are merchant names as printed on Israeli statements: Hebrew, English, or mixed, often
truncated, sometimes with a branch name or city.

For each numbered item choose exactly one category from the allowed list. Use the merchant's main
business. When the merchant is unclear, choose "אחר" rather than guessing. Personal names (e.g. a
private person paid by transfer) belong to "העברות".

Return only the JSON described by the schema."""


def normalize_merchant(description: str) -> str:
    """'שופרסל דיל סניף 123 ת"א' → 'שופרסל דיל', 'PAYPAL *NETFLIX 4029357733' → 'paypal *netflix'."""
    text = description.lower()
    text = re.sub(r"סניף.*$", "", text)
    text = re.sub(r"\b(בע\"מ|בעמ|ltd|inc)\b", "", text)
    text = re.sub(r"[\d#\-_/\\.,:;'\"()]+", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text[:60] or description.strip()[:60]


def match_keyword(text: str, table: list[tuple[str, str]]) -> str | None:
    hay = f" {text.lower()} "
    for keyword, category in table:
        if keyword in hay:
            return category
    return None


@dataclass
class CategorizeStats:
    by_rule: int = 0
    by_merchant: int = 0
    by_known: int = 0
    by_hint: int = 0
    by_ai: int = 0
    sent_to_ai: int = 0
    left: int = 0


class CategorizerAgent(BaseAgent):
    name = "categorizer"
    system_prompt = SYSTEM_PROMPT
    smart = False
    effort = "low"

    async def classify(self, names: list[str], categories: list[str]) -> tuple[dict[int, str], object]:
        schema = {
            "type": "object",
            "properties": {
                "items": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "i": {"type": "integer"},
                            "category": {"type": "string", "enum": categories},
                        },
                        "required": ["i", "category"],
                        "additionalProperties": False,
                    },
                }
            },
            "required": ["items"],
            "additionalProperties": False,
        }
        lines = "\n".join(f"{i}. {n}" for i, n in enumerate(names))
        prompt = f"Allowed categories: {', '.join(categories)}\n\nItems:\n{lines}"
        result = await self.call(prompt, max_tokens=4000, schema=schema)
        out = {}
        for item in result.data.get("items", []):
            if 0 <= item["i"] < len(names) and item["category"] in categories:
                out[item["i"]] = item["category"]
        return out, result


async def categorize(
    db: AsyncSession, user_id: int, agent: CategorizerAgent | None = None, *, use_ai: bool = True
) -> CategorizeStats:
    """Categorize every uncategorized transaction of the user. Caller commits."""
    stats = CategorizeStats()
    await lock_user_finance(db, user_id)
    cats = {c.name_he: c.id for c in await db.scalars(select(Category))}
    other_id = cats.get("אחר")
    rules = list(await db.scalars(select(MerchantRule).where(MerchantRule.user_id == user_id)))
    txns = list(
        await db.scalars(
            select(Transaction).where(
                Transaction.user_id == user_id,
                Transaction.category_id.is_(None),
                Transaction.kind.in_(CATEGORIZED_KINDS),
            )
        )
    )
    if not txns:
        return stats

    merchants: dict[str, Merchant] = {}
    names = {normalize_merchant(t.description) for t in txns}
    for m in await db.scalars(select(Merchant).where(Merchant.normalized_name.in_(names))):
        merchants[m.normalized_name] = m

    unknown: dict[str, list[Transaction]] = {}
    for t in txns:
        key = normalize_merchant(t.description)
        merchant = merchants.get(key)
        if merchant is None:
            # Merchants are shared across users: insert-or-ignore, then read back.
            await db.execute(
                pg_insert(Merchant)
                .values(normalized_name=key, display_name=t.description[:200])
                .on_conflict_do_nothing(index_elements=["normalized_name"])
            )
            merchant = await db.scalar(select(Merchant).where(Merchant.normalized_name == key))
            merchants[key] = merchant
        t.merchant_id = merchant.id

        rule = next((r for r in rules if r.pattern.lower() in t.description.lower()), None)
        if rule is not None:
            t.category_id = rule.category_id
            stats.by_rule += 1
            continue
        if merchant.category_id is not None:
            t.category_id = merchant.category_id
            stats.by_merchant += 1
            continue
        if t.kind == "transfer":
            t.category_id = merchant.category_id = cats.get("העברות")
            merchant.category_source = "known"
            stats.by_known += 1
            continue
        known = match_keyword(t.description, KNOWN)
        if known in cats:
            t.category_id = merchant.category_id = cats[known]
            merchant.category_source = "known"
            stats.by_known += 1
            continue
        hint = match_keyword(t.category_hint or "", HINTS)
        if hint in cats:
            t.category_id = merchant.category_id = cats[hint]
            merchant.category_source = "hint"
            stats.by_hint += 1
            continue
        unknown.setdefault(key, []).append(t)

    if unknown and use_ai and get_settings().anthropic_api_key is not None:
        agent = agent or CategorizerAgent()
        keys = list(unknown)
        try:
            await agent.check_budget(db)
            for start in range(0, len(keys), AI_BATCH):
                batch = keys[start : start + AI_BATCH]
                shown = [merchants[k].display_name for k in batch]
                answers, result = await agent.classify(shown, list(cats))
                await agent.record(db, user_id, result)
                stats.sent_to_ai += len(batch)
                for idx, key in enumerate(batch):
                    category_id = cats.get(answers.get(idx, ""), other_id)
                    merchant = merchants[key]
                    merchant.category_id, merchant.category_source = category_id, "ai"
                    for t in unknown.pop(key):
                        t.category_id = category_id
                        stats.by_ai += 1
        except (BudgetExceededError, AgentRefusedError) as exc:
            await agent.record(db, user_id, status="skipped", error=type(exc).__name__)
    stats.left = sum(len(v) for v in unknown.values())
    await db.flush()
    return stats


async def correct_category(db: AsyncSession, user_id: int, txn: Transaction, category_id: int) -> int:
    """Owner fixed a category in the dashboard: remember it for the merchant and apply it to all of
    that merchant's transactions. Returns how many transactions changed."""
    txn.category_id = category_id
    changed = 1
    if txn.merchant_id is not None:
        merchant = await db.get(Merchant, txn.merchant_id)
        merchant.category_id, merchant.category_source = category_id, "user"
        exists = await db.scalar(
            select(MerchantRule).where(
                MerchantRule.user_id == user_id, MerchantRule.pattern == merchant.normalized_name
            )
        )
        if exists:
            exists.category_id = category_id
        else:
            db.add(MerchantRule(user_id=user_id, pattern=merchant.normalized_name, category_id=category_id))
        for other in await db.scalars(
            select(Transaction).where(
                Transaction.user_id == user_id,
                Transaction.merchant_id == merchant.id,
                Transaction.id != txn.id,
            )
        ):
            other.category_id = category_id
            changed += 1
    await db.flush()
    return changed
