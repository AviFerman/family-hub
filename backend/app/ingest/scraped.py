"""Convert the scraper service's JSON into a ParseResult (same shape as a parsed file)."""

from __future__ import annotations

from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal
from typing import Any
from zoneinfo import ZoneInfo

from app.ingest.base import ParseResult, RawTransaction
from app.security.otp_filter import is_otp

# scraper company id → our institution / source name
SOURCE = {"isracard": "isracard", "amex": "amex", "max": "max", "visaCal": "cal"}
_TZ = ZoneInfo("Asia/Jerusalem")


def _local_date(value: str | None) -> date | None:
    if not value:
        return None
    # Sites report local midnight as UTC (e.g. 2026-11-01T22:00:00Z == 2 Nov in Israel).
    return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(_TZ).date()


def _agorot(value: Any) -> int | None:
    if value is None:
        return None
    return int((Decimal(str(value)) * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def to_parse_result(company: str, payload: dict[str, Any]) -> tuple[ParseResult, int]:
    """Returns the result and how many rows were dropped by the OTP filter."""
    source = SOURCE[company]
    result = ParseResult(source=source)
    dropped = 0
    for account in payload.get("accounts", []):
        digits = "".join(c for c in str(account.get("accountNumber", "")) if c.isdigit())
        ref = digits[-4:] or "0000"
        for t in account.get("txns", []):
            description = str(t.get("description") or "").strip()
            memo = (t.get("memo") or "").strip() or None
            if is_otp(description) or (memo and is_otp(memo)):
                dropped += 1  # fail-closed: never store anything that may carry a one-time code
                continue
            charged = _agorot(t.get("chargedAmount"))
            original = _agorot(t.get("originalAmount"))
            amount = charged if charged not in (None, 0) else original
            if amount is None or not description:
                continue
            txn_date = _local_date(t.get("date"))
            if txn_date is None:
                continue
            currency = (t.get("originalCurrency") or "ILS").upper().replace("NIS", "ILS")
            foreign = currency != "ILS"
            inst = t.get("installments") or {}
            result.transactions.append(
                RawTransaction(
                    source=source,
                    account_ref=ref,
                    txn_date=txn_date,
                    charge_date=_local_date(t.get("processedDate")),
                    amount_agorot=amount,
                    description=description,
                    original_amount_agorot=original if foreign else None,
                    original_currency=currency if foreign else None,
                    is_foreign=foreign,
                    category_hint=t.get("category") or None,
                    installment_no=inst.get("number"),
                    installments_total=inst.get("total"),
                    is_recurring=bool(memo and "הוראת קבע" in memo),
                    status="pending" if t.get("status") == "pending" else "posted",
                    kind="refund" if amount > 0 else "expense",
                    reference=t.get("identifier"),
                    notes=memo,
                )
            )
    return result, dropped
