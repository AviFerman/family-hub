"""Finance read API for the dashboard (all amounts in agorot; the UI formats ₪)."""

from __future__ import annotations

from datetime import UTC, date, datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import Select, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.base import month_to_date_cost
from app.agents.categorizer import correct_category
from app.agents.finance_insights import add_months
from app.api.deps import require_finance
from app.auth.sessions import current_user
from app.config import get_settings
from app.db import get_session
from app.ingest.service import reconcile
from app.models import User
from app.models.finance import Account, Anomaly, Category, Insight, ScraperRun, Transaction

router = APIRouter(prefix="/api/finance", tags=["finance"], dependencies=[Depends(require_finance)])
SPEND_KINDS = ("expense", "refund")


def _month_bounds(month: str | None) -> tuple[date, date]:
    if month:
        try:
            first = datetime.strptime(month, "%Y-%m").date()
        except ValueError as exc:
            raise HTTPException(status_code=422, detail="month must be YYYY-MM") from exc
    else:
        first = datetime.now(UTC).date().replace(day=1)
    return first, add_months(first, 1)


def _spend_query(user_id: int) -> Select:
    return select(func.coalesce(-func.sum(Transaction.amount_agorot), 0)).where(
        Transaction.user_id == user_id, Transaction.kind.in_(SPEND_KINDS)
    )


@router.get("/summary")
async def summary(
    month: str | None = None, user: User = Depends(current_user), db: AsyncSession = Depends(get_session)
) -> dict:
    first, nxt = _month_bounds(month)
    year_start = add_months(first, -12)
    in_month = (Transaction.txn_date >= first, Transaction.txn_date < nxt)

    total = int(await db.scalar(_spend_query(user.id).where(*in_month)))

    # Monthly trend for the 12 months before this one (+ this month).
    m = func.date_trunc("month", Transaction.txn_date)
    trend_rows = (
        await db.execute(
            select(m, func.coalesce(-func.sum(Transaction.amount_agorot), 0))
            .where(
                Transaction.user_id == user.id,
                Transaction.kind.in_(SPEND_KINDS),
                Transaction.txn_date >= year_start,
                Transaction.txn_date < nxt,
            )
            .group_by(m)
            .order_by(m)
        )
    ).all()
    trend = {r[0].date().strftime("%Y-%m"): int(r[1]) for r in trend_rows}
    months = [add_months(year_start, i).strftime("%Y-%m") for i in range(13)]
    previous = [trend.get(k, 0) for k in months[:-1] if trend.get(k, 0) > 0]
    avg = int(sum(previous) / len(previous)) if previous else 0

    cat_rows = (
        await db.execute(
            select(
                Category.id,
                Category.name_he,
                Category.icon,
                func.coalesce(-func.sum(Transaction.amount_agorot), 0),
            )
            .select_from(Transaction)
            .outerjoin(Category, Category.id == Transaction.category_id)
            .where(Transaction.user_id == user.id, Transaction.kind.in_(SPEND_KINDS), *in_month)
            .group_by(Category.id, Category.name_he, Category.icon)
            .order_by(func.sum(Transaction.amount_agorot))
        )
    ).all()
    card_rows = (
        await db.execute(
            select(
                Account.id,
                Account.label,
                Account.kind,
                func.coalesce(-func.sum(Transaction.amount_agorot), 0),
            )
            .join(Account, Account.id == Transaction.account_id)
            .where(Transaction.user_id == user.id, Transaction.kind.in_(SPEND_KINDS), *in_month)
            .group_by(Account.id, Account.label, Account.kind)
            .order_by(func.sum(Transaction.amount_agorot))
        )
    ).all()
    open_anomalies = await db.scalar(
        select(func.count()).select_from(Anomaly).where(Anomaly.user_id == user.id, Anomaly.status == "open")
    )
    accounts = list(await db.scalars(select(Account).where(Account.user_id == user.id).order_by(Account.id)))
    last_run = await db.scalar(
        select(ScraperRun).where(ScraperRun.user_id == user.id).order_by(ScraperRun.id.desc()).limit(1)
    )
    mismatches = await reconcile(db, user.id)
    return {
        "month": first.strftime("%Y-%m"),
        "total_agorot": total,
        "avg_12m_agorot": avg,
        "open_anomalies": open_anomalies,
        "by_category": [
            {"category_id": r[0], "name": r[1] or "ללא קטגוריה", "icon": r[2], "agorot": int(r[3])}
            for r in cat_rows
        ],
        "by_account": [
            {"account_id": r[0], "label": r[1], "kind": r[2], "agorot": int(r[3])} for r in card_rows
        ],
        "trend": [{"month": k, "agorot": trend.get(k, 0)} for k in months],
        "accounts": [
            {
                "id": a.id,
                "label": a.label,
                "kind": a.kind,
                "institution": a.institution,
                "last_synced_at": a.last_synced_at.isoformat() if a.last_synced_at else None,
            }
            for a in accounts
        ],
        "last_sync": {
            "company": last_run.company,
            "status": last_run.status,
            "at": (last_run.finished_at or last_run.started_at).isoformat(),
        }
        if last_run
        else None,
        "missing_data": [
            {
                "card_last4": x.card_last4,
                "card_label": x.card_label,
                "charge_date": x.charge_date.isoformat(),
                "missing_agorot": x.missing_agorot,
            }
            for x in mismatches
        ],
        "ai_cost_month_usd": round(await month_to_date_cost(db), 4),
        "ai_budget_usd": get_settings().ai_monthly_budget_usd,
    }


@router.get("/categories")
async def categories(user: User = Depends(current_user), db: AsyncSession = Depends(get_session)) -> list:
    rows = await db.scalars(select(Category).order_by(Category.id))
    return [{"id": c.id, "name": c.name_he, "icon": c.icon, "is_spending": c.is_spending} for c in rows]


def _txn_out(t: Transaction, account: Account, category: Category | None) -> dict:
    return {
        "id": t.id,
        "date": t.txn_date.isoformat(),
        "charge_date": t.charge_date.isoformat() if t.charge_date else None,
        "description": t.description,
        "agorot": t.amount_agorot,
        "original_agorot": t.original_amount_agorot,
        "original_currency": t.original_currency,
        "account": account.label,
        "category_id": category.id if category else None,
        "category": category.name_he if category else None,
        "kind": t.kind,
        "status": t.status,
        "installment": f"{t.installment_no}/{t.installments_total}" if t.installments_total else None,
        "notes": t.notes,
    }


@router.get("/transactions")
async def transactions(
    month: str | None = None,
    q: str | None = Query(default=None, max_length=100),
    category_id: int | None = None,
    account_id: int | None = None,
    uncategorized: bool = False,
    limit: int = Query(default=100, le=500),
    offset: int = Query(default=0, ge=0),
    user: User = Depends(current_user),
    db: AsyncSession = Depends(get_session),
) -> dict:
    first, nxt = _month_bounds(month)
    stmt = (
        select(Transaction, Account, Category)
        .join(Account, Account.id == Transaction.account_id)
        .outerjoin(Category, Category.id == Transaction.category_id)
        .where(Transaction.user_id == user.id, Transaction.txn_date >= first, Transaction.txn_date < nxt)
    )
    if q:
        like = f"%{q}%"
        stmt = stmt.where(or_(Transaction.description.ilike(like), Transaction.notes.ilike(like)))
    if category_id is not None:
        stmt = stmt.where(Transaction.category_id == category_id)
    if account_id is not None:
        stmt = stmt.where(Transaction.account_id == account_id)
    if uncategorized:
        stmt = stmt.where(Transaction.category_id.is_(None), Transaction.kind.in_(SPEND_KINDS))
    total = await db.scalar(select(func.count()).select_from(stmt.subquery()))
    rows = (
        await db.execute(
            stmt.order_by(Transaction.txn_date.desc(), Transaction.id.desc()).limit(limit).offset(offset)
        )
    ).all()
    return {"total": total, "items": [_txn_out(t, a, c) for t, a, c in rows]}


class CategoryPatch(BaseModel):
    category_id: int


@router.patch("/transactions/{txn_id}")
async def set_category(
    txn_id: int,
    body: CategoryPatch,
    user: User = Depends(current_user),
    db: AsyncSession = Depends(get_session),
) -> dict:
    txn = await db.get(Transaction, txn_id)
    if txn is None or txn.user_id != user.id:
        raise HTTPException(status_code=404)
    if await db.get(Category, body.category_id) is None:
        raise HTTPException(status_code=422, detail="unknown category")
    changed = await correct_category(db, user.id, txn, body.category_id)
    await db.commit()
    return {"changed": changed}


@router.get("/anomalies")
async def anomalies(
    status: Literal["open", "all"] = "open",
    user: User = Depends(current_user),
    db: AsyncSession = Depends(get_session),
) -> list:
    stmt = (
        select(Anomaly, Transaction, Account)
        .join(Transaction, Transaction.id == Anomaly.transaction_id)
        .join(Account, Account.id == Transaction.account_id)
        .where(Anomaly.user_id == user.id)
        .order_by(Anomaly.id.desc())
        .limit(200)
    )
    if status == "open":
        stmt = stmt.where(Anomaly.status == "open")
    out = []
    for a, t, acct in (await db.execute(stmt)).all():
        out.append(
            {
                "id": a.id,
                "kind": a.kind,
                "status": a.status,
                "explanation": a.explanation_he,
                "alerted": a.notify,
                "date": t.txn_date.isoformat(),
                "description": t.description,
                "agorot": t.amount_agorot,
                "account": acct.label,
            }
        )
    return out


class AnomalyPatch(BaseModel):
    status: Literal["confirmed_ok", "suspicious", "open"]


@router.patch("/anomalies/{anomaly_id}")
async def set_anomaly(
    anomaly_id: int,
    body: AnomalyPatch,
    user: User = Depends(current_user),
    db: AsyncSession = Depends(get_session),
) -> dict:
    a = await db.get(Anomaly, anomaly_id)
    if a is None or a.user_id != user.id:
        raise HTTPException(status_code=404)
    a.status = body.status
    await db.commit()
    return {"id": a.id, "status": a.status}


@router.get("/insights")
async def insights(user: User = Depends(current_user), db: AsyncSession = Depends(get_session)) -> list:
    rows = await db.scalars(
        select(Insight).where(Insight.user_id == user.id).order_by(Insight.id.desc()).limit(10)
    )
    return [
        {
            "id": i.id,
            "title": i.title_he,
            "body": i.body_he,
            "period": i.period,
            "created_at": i.created_at.isoformat(),
        }
        for i in rows
    ]
