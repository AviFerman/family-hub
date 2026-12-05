"""Shared types and helpers for bank / card file parsers.

Sign convention: ``amount_agorot`` is negative for money leaving the family (expenses, card settlements,
loan payments) and positive for money coming in (refunds, income).
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from typing import Literal

Kind = Literal["expense", "refund", "income", "card_settlement", "loan", "fee", "benefit", "transfer"]
Status = Literal["posted", "pending"]

_BIDI = re.compile(r"[‎‏‪-‮⁦-⁩]")
_CURRENCY = {
    "₪": "ILS",
    'ש"ח': "ILS",
    "ILS": "ILS",
    "$": "USD",
    "USD": "USD",
    "€": "EUR",
    "EUR": "EUR",
    "£": "GBP",
    "GBP": "GBP",
}


class ParseError(ValueError):
    """The file looks like a known source but its content is inconsistent (e.g. totals don't match)."""


@dataclass
class RawTransaction:
    source: str  # isracard | amex | max | cal | hapoalim
    account_ref: str  # card last 4, or "acct-<last4>" for bank accounts
    txn_date: date
    amount_agorot: int
    description: str
    charge_date: date | None = None
    currency: str = "ILS"
    original_amount_agorot: int | None = None
    original_currency: str | None = None
    category_hint: str | None = None
    installment_no: int | None = None
    installments_total: int | None = None
    is_foreign: bool = False
    is_recurring: bool = False
    status: Status = "posted"
    kind: Kind = "expense"
    reference: str | None = None
    balance_agorot: int | None = None
    notes: str | None = None

    @property
    def dedup_key(self) -> str:
        parts = [
            self.source,
            self.account_ref,
            self.txn_date.isoformat(),
            str(self.amount_agorot),
            self.description.strip(),
            str(self.installment_no or ""),
            self.reference or "",
            self.status,
            str(self.balance_agorot if self.balance_agorot is not None else ""),
        ]
        return hashlib.sha256("|".join(parts).encode()).hexdigest()


@dataclass
class CardTotal:
    """A monthly card total debited from the bank account (used for reconciliation only)."""

    charge_date: date
    card_label: str
    card_last4: str
    amount_agorot: int


@dataclass
class ParseResult:
    source: str
    transactions: list[RawTransaction] = field(default_factory=list)
    card_totals: list[CardTotal] = field(default_factory=list)
    statement_total_agorot: int | None = None
    account_ref: str | None = None
    warnings: list[str] = field(default_factory=list)


# ---------- helpers ----------


def clean(value: object) -> str:
    """Text of a cell without bidi marks, line breaks or repeated spaces."""
    if value is None:
        return ""
    text = _BIDI.sub("", str(value)).replace("\n", " ")
    return re.sub(r"\s+", " ", text).strip()


def to_agorot(value: object) -> int:
    """'₪ 2,522.80' / '160₪' / 17.9 / '-19.90' → integer agorot."""
    if isinstance(value, (int, float, Decimal)):
        dec = Decimal(str(value))
    else:
        text = clean(value)
        text = re.sub(r"[^\d.,\-]", "", text).replace(",", "")
        if text in ("", "-", "."):
            raise ParseError(f"not an amount: {value!r}")
        dec = Decimal(text)
    return int((dec * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def currency_code(value: object) -> str:
    text = clean(value)
    return _CURRENCY.get(text, text.upper() or "ILS")


def parse_date(value: object) -> date:
    """Accepts datetime, 'dd.mm.yy', 'dd/mm/yyyy', 'dd-mm-yyyy', 'yyyy-mm-dd'."""
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = clean(value)
    for fmt in ("%d.%m.%y", "%d.%m.%Y", "%d/%m/%Y", "%d/%m/%y", "%d-%m-%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    raise ParseError(f"not a date: {value!r}")


def looks_like_date(value: object) -> bool:
    try:
        parse_date(value)
        return True
    except ParseError:
        return False


_INSTALLMENT = re.compile(r"תשלום\s+(\d+)\s+מתוך\s+(\d+)")


def installments(text: str) -> tuple[int | None, int | None]:
    m = _INSTALLMENT.search(text)
    return (int(m.group(1)), int(m.group(2))) if m else (None, None)


def load_xlsx_rows(path: Path) -> list[tuple[str, list[tuple]]]:
    """All sheets as (title, rows). Read-only, values only, no macros executed."""
    import openpyxl

    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    try:
        return [(ws.title, [tuple(r) for r in ws.iter_rows(values_only=True)]) for ws in wb.worksheets]
    finally:
        wb.close()


def header_index(row: tuple, names: dict[str, tuple[str, ...]]) -> dict[str, int]:
    """Map logical column names to indexes by matching (cleaned) header text prefixes."""
    cells = [clean(c) for c in row]
    found: dict[str, int] = {}
    for key, options in names.items():
        for i, cell in enumerate(cells):
            if any(cell.startswith(opt) for opt in options):
                found[key] = i
                break
    return found
