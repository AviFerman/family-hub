"""Shared API dependencies."""

from fastapi import HTTPException

from app.config import get_settings


def require_finance() -> None:
    """Finance endpoints answer 404 while finance is switched off (FINANCE_ENABLED=false)."""
    if not get_settings().finance_enabled:
        raise HTTPException(status_code=404, detail="finance is switched off")
