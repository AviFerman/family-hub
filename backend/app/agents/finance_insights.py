"""finance_insights (weekly): 3–5 Hebrew saving tips. The numbers are computed here in SQL/Python;
Sonnet only reads the summary and writes the tips."""

from __future__ import annotations

import json
from collections import defaultdict
from dataclasses import dataclass
from datetime import date

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.base import AgentRefusedError, BaseAgent, BudgetExceededError
from app.config import get_settings
from app.models.finance import Category, Insight, Merchant, Transaction

SYSTEM_PROMPT = """You are a careful family-finance advisor for an Israeli household. You receive a JSON
summary of the family's spending (amounts in ILS): monthly totals per category for the last months,
recurring charges (likely subscriptions), bank fees, and the biggest merchants.

Write 3 to 5 practical saving tips in Hebrew, each grounded in a specific number from the summary.
Prefer concrete actions available in Israel (switching a cellular/internet plan, cancelling an unused
subscription, asking the bank to cut account fees, comparing insurance, shopping at a cheaper chain).
Estimate a realistic monthly saving in ILS when the data supports it, otherwise null.
Do not invent numbers that are not in the summary. Keep each tip under 60 words.
Return only the JSON described by the schema."""

SCHEMA = {
    "type": "object",
    "properties": {
        "tips": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "title": {"type": "string"},
                    "body": {"type": "string"},
                    "monthly_saving_ils": {"type": ["number", "null"]},
                },
                "required": ["title", "body", "monthly_saving_ils"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["tips"],
    "additionalProperties": False,
}


@dataclass
class Summary:
    months: list[str]
    by_category: dict[str, dict[str, int]]
    recurring: list[dict]
    bank_fees: dict[str, int]
    top_merchants: list[dict]

    def as_json(self) -> str:
        return json.dumps(self.__dict__, ensure_ascii=False)


def _month(d: date) -> str:
    return f"{d.year}-{d.month:02d}"


def add_months(d: date, n: int) -> date:
    """First day of the month ``n`` months after ``d``'s month (n may be negative)."""
    index = d.year * 12 + d.month - 1 + n
    return date(index // 12, index % 12 + 1, 1)


async def build_summary(db: AsyncSession, user_id: int, today: date, months: int = 4) -> Summary:
    first = add_months(today, -months)
    month_keys = [_month(add_months(first, i)) for i in range(months)]
    rows = (
        await db.execute(
            select(Transaction, Category.name_he, Merchant.display_name)
            .outerjoin(Category, Category.id == Transaction.category_id)
            .outerjoin(Merchant, Merchant.id == Transaction.merchant_id)
            .where(
                Transaction.user_id == user_id,
                Transaction.status == "posted",
                Transaction.txn_date >= first,
                Transaction.txn_date < today.replace(day=1),
            )
        )
    ).all()

    by_category: dict[str, dict[str, int]] = defaultdict(lambda: dict.fromkeys(month_keys, 0))
    fees: dict[str, int] = dict.fromkeys(month_keys, 0)
    merchant_months: dict[str, dict[str, int]] = defaultdict(dict)
    merchant_total: dict[str, int] = defaultdict(int)
    for t, category, merchant in rows:
        m = _month(t.txn_date)
        ils = -t.amount_agorot // 100
        if t.kind == "fee":
            fees[m] += ils
        if t.kind not in ("expense", "refund"):
            continue
        by_category[category or "ללא קטגוריה"][m] += ils
        name = merchant or t.description
        merchant_total[name] += ils
        merchant_months[name][m] = merchant_months[name].get(m, 0) + ils

    recurring = [
        {"merchant": n, "monthly_ils": round(sum(v.values()) / len(v))}
        for n, v in merchant_months.items()
        if len(v) >= min(3, months) and max(v.values()) <= 1.15 * max(1, min(v.values()))
    ]
    top = sorted(merchant_total.items(), key=lambda kv: kv[1], reverse=True)[:10]
    return Summary(
        months=month_keys,
        by_category=dict(by_category),
        recurring=sorted(recurring, key=lambda r: r["monthly_ils"], reverse=True)[:15],
        bank_fees=fees,
        top_merchants=[{"merchant": n, "total_ils": v} for n, v in top],
    )


class FinanceInsightsAgent(BaseAgent):
    name = "finance_insights"
    system_prompt = SYSTEM_PROMPT
    smart = True
    effort = "medium"


def week_period(today: date) -> str:
    year, week, _ = today.isocalendar()
    return f"{year}-W{week:02d}"


async def generate(
    db: AsyncSession, user_id: int, today: date, agent: FinanceInsightsAgent | None = None
) -> list[Insight]:
    """Write this week's tips once. Caller commits."""
    period = week_period(today)
    done = await db.scalar(
        select(Insight.id).where(
            Insight.user_id == user_id, Insight.agent == FinanceInsightsAgent.name, Insight.period == period
        )
    )
    if done or get_settings().anthropic_api_key is None:
        return []
    summary = await build_summary(db, user_id, today)
    if not summary.by_category:
        return []
    agent = agent or FinanceInsightsAgent()
    try:
        await agent.check_budget(db)
        result = await agent.call(summary.as_json(), max_tokens=3000, schema=SCHEMA)
    except (BudgetExceededError, AgentRefusedError) as exc:
        await agent.record(db, user_id, status="skipped", error=type(exc).__name__)
        return []
    await agent.record(db, user_id, result)
    out = []
    for tip in result.data["tips"][:5]:
        saving = tip.get("monthly_saving_ils")
        body = tip["body"] + (f"\n\nחיסכון משוער: ₪{saving:,.0f} בחודש" if saving else "")
        row = Insight(
            user_id=user_id,
            agent=agent.name,
            kind="saving_tip",
            title_he=tip["title"][:200],
            body_he=body,
            period=period,
        )
        db.add(row)
        out.append(row)
    await db.flush()
    return out
