"""Isracard / American Express web export ("פירוט עסקאות").

Layout: title rows (month, card name " - <last4>", charge day), then up to three sections, each with its
own header row:
  * "עסקאות שטרם נקלטו"        — not yet posted → status=pending
  * "עסקאות למועד חיוב"        — charged this cycle; must sum to "סה"כ לחיוב החודש"
  * "עסקאות בחיוב מחוץ למועד" — charged outside the cycle (own bank-debit date column)
Foreign-currency sections ("חו"ל") are handled the same way with is_foreign=True.
"""

from __future__ import annotations

import re
from datetime import date
from pathlib import Path

from app.ingest.base import (
    ParseError,
    ParseResult,
    RawTransaction,
    clean,
    currency_code,
    header_index,
    installments,
    load_xlsx_rows,
    looks_like_date,
    parse_date,
    to_agorot,
)

_HEBREW_MONTHS = {
    "ינואר": 1,
    "פברואר": 2,
    "מרץ": 3,
    "אפריל": 4,
    "מאי": 5,
    "יוני": 6,
    "יולי": 7,
    "אוגוסט": 8,
    "ספטמבר": 9,
    "אוקטובר": 10,
    "נובמבר": 11,
    "דצמבר": 12,
}
_CARD_TITLE = re.compile(r"^(?P<name>.+?)\s+-\s+(?P<last4>\d{4})$")
_CHARGE_DAY = re.compile(r"לחיוב ב-(\d{1,2})\.(\d{1,2})")
_DISCOUNT = re.compile(r"הנחה\s*₪?\s*([\d.,]+)")

COLUMNS = {
    "date": ("תאריך רכישה", "תאריך עסקה"),
    "merchant": ("שם בית עסק", "שם בית העסק"),
    "amount": ("סכום עסקה",),
    "currency": ("מטבע עסקה",),
    "charge": ("סכום חיוב",),
    "charge_currency": ("מטבע חיוב",),
    "voucher": ("מס' שובר", "מספר שובר"),
    "details": ("פירוט נוסף",),
    "bank_date": ("חיוב בחשבון הבנק",),
}


def detect(path: Path) -> bool:
    if path.suffix.lower() not in (".xlsx", ".xls"):
        return False
    sheets = load_xlsx_rows(path)
    if not sheets or clean(sheets[0][0]) != "פירוט עסקאות":
        return False
    return any(_CARD_TITLE.match(clean(c)) for r in sheets[0][1][:10] for c in r if c is not None)


def parse(path: Path) -> ParseResult:
    rows = load_xlsx_rows(path)[0][1]

    month_year: tuple[int, int] | None = None
    card_name, last4 = "", ""
    charge_dm: tuple[int, int] | None = None
    for r in rows[:12]:
        cells = [clean(c) for c in r if c is not None]
        for c in cells:
            parts = c.split()
            if len(parts) == 2 and parts[0] in _HEBREW_MONTHS and parts[1].isdigit():
                month_year = (_HEBREW_MONTHS[parts[0]], int(parts[1]))
            if m := _CARD_TITLE.match(c):
                card_name, last4 = m.group("name"), m.group("last4")
            if m := _CHARGE_DAY.search(c):
                charge_dm = (int(m.group(1)), int(m.group(2)))
    if not last4:
        raise ParseError("card title row not found")

    source = "amex" if "אמריקן אקספרס" in card_name else "isracard"
    charge_date = None
    if month_year and charge_dm:
        charge_date = date(month_year[1], charge_dm[1], charge_dm[0])

    result = ParseResult(source=source, account_ref=last4)
    section_status, section_foreign, in_cycle = "posted", False, False
    cols: dict[str, int] = {}
    cycle_sum = 0

    for r in rows:
        nonempty = [c for c in r if c is not None and clean(c)]
        first = clean(nonempty[0]) if nonempty else ""
        if not first:
            continue
        if first.startswith("עסקאות") and len(nonempty) == 1:
            section_status = "pending" if "שטרם נקלטו" in first else "posted"
            section_foreign = 'חו"ל' in first or 'מט"ח' in first
            in_cycle = "למועד חיוב" in first and "מחוץ" not in first
            cols = {}
            continue
        if first.startswith("תאריך"):
            cols = header_index(r, COLUMNS)
            continue
        if first.startswith('סה"כ'):
            if first.startswith('סה"כ לחיוב החודש'):
                numbers = [c for c in nonempty[1:] if isinstance(c, (int, float))]
                if numbers:
                    result.statement_total_agorot = to_agorot(numbers[0])
            continue
        if not cols or not looks_like_date(r[cols["date"]]):
            continue

        def cell(key: str, row: tuple = r, c: dict[str, int] = cols) -> object:
            return row[c[key]] if key in c and c[key] < len(row) else None

        amount = to_agorot(cell("amount"))
        charged = to_agorot(cell("charge")) if cell("charge") is not None else amount
        currency = currency_code(cell("currency"))
        details = clean(cell("details"))
        inst_no, inst_total = installments(details)
        bank_date = cell("bank_date")
        txn = RawTransaction(
            source=source,
            account_ref=last4,
            txn_date=parse_date(cell("date")),
            charge_date=parse_date(bank_date) if bank_date else charge_date,
            amount_agorot=-charged,
            currency=currency_code(cell("charge_currency")) if cell("charge_currency") else "ILS",
            original_amount_agorot=-amount if (amount != charged or currency != "ILS") else None,
            original_currency=currency if currency != "ILS" else None,
            description=clean(cell("merchant")),
            installment_no=inst_no,
            installments_total=inst_total,
            is_foreign=section_foreign or currency != "ILS",
            is_recurring="הוראת קבע" in details,
            status=section_status,  # type: ignore[arg-type]
            kind="refund" if charged < 0 else "expense",
            reference=clean(cell("voucher")) or None,
            notes=details or None,
        )
        if _DISCOUNT.search(details):
            txn.notes = details
        result.transactions.append(txn)
        if in_cycle:
            cycle_sum += charged

    if result.statement_total_agorot is not None and abs(cycle_sum - result.statement_total_agorot) > 1:
        raise ParseError(
            f"cycle total mismatch: rows {cycle_sum / 100:.2f} vs statement "
            f"{result.statement_total_agorot / 100:.2f}"
        )
    return result
