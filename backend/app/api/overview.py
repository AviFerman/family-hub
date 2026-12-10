"""Home page data that does not depend on finance: which parts are on, and this month's AI cost."""

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.base import month_to_date_cost
from app.auth.sessions import current_user
from app.config import get_settings
from app.db import get_session
from app.models import User

router = APIRouter(prefix="/api/overview", tags=["overview"])


@router.get("")
async def overview(user: User = Depends(current_user), db: AsyncSession = Depends(get_session)) -> dict:
    settings = get_settings()
    return {
        "finance_enabled": settings.finance_enabled,
        "ai_cost_month_usd": round(await month_to_date_cost(db), 4),
        "ai_budget_usd": settings.ai_monthly_budget_usd,
    }
