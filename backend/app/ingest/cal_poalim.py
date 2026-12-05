"""Cal cards issued by Bank Hapoalim, exported from the Hapoalim site
("פירוט עסקאות לחשבון הפועלים ... לכרטיס ... המסתיים ב-0085"). One card, one charge date."""

from __future__ import annotations

import re
from pathlib import Path

from app.ingest.base import (
    ParseError,
    ParseResult,
    RawTransaction,
    clean,
    header_index,
    installments,
    load_xlsx_rows,
    looks_like_date,
    parse_date,
    to_agorot,
)

_TITLE = re.compile(r"^פירוט עסקאות לחשבון הפועלים.*המסתיים ב-(\d{4})")
_CHARGE = re.compile(r"לחיוב ב-(\d{2}/\d{2}/\d{4}):\s*([\d,.\-]+)")

COLUMNS = {
    "date": ("תאריך עסקה",),
    "merchant": ("שם בית עסק",),
    "amount": ("סכום עסקה",),
    "charge": ("סכום חיוב",),
    "type": ("סוג עסקה",),
    "branch": ("ענף",),
    "notes": ("הערות",),
}


def detect(path: Path) -> bool:
    if path.suffix.lower() not in (".xlsx", ".xls"):
        return False
    rows = load_xlsx_rows(path)[0][1]
    return bool(rows and rows[0] and _TITLE.match(clean(rows[0][0])))


def parse(path: Path) -> ParseResult:
    rows = load_xlsx_rows(path)[0][1]
    m = _TITLE.match(clean(rows[0][0]))
    if not m:
        raise ParseError("Cal/Hapoalim title not found")
    last4 = m.group(1)
    result = ParseResult(source="cal", account_ref=last4)
    charge_date = None
    cols: dict[str, int] = {}
    for r in rows[1:]:
        first = clean(r[0]) if r else ""
        if cm := _CHARGE.search(first):
            charge_date = parse_date(cm.group(1))
            result.statement_total_agorot = to_agorot(cm.group(2))
            continue
        if first.startswith("תאריך"):
            cols = header_index(r, COLUMNS)
            continue
        if not cols or not looks_like_date(r[cols["date"]]):
            continue
        amount = to_agorot(r[cols["amount"]])
        charged = to_agorot(r[cols["charge"]])
        notes = clean(r[cols["notes"]]) if "notes" in cols and cols["notes"] < len(r) else ""
        ttype = clean(r[cols["type"]])
        inst_no, inst_total = installments(f"{ttype} {notes}")
        result.transactions.append(
            RawTransaction(
                source="cal",
                account_ref=last4,
                txn_date=parse_date(r[cols["date"]]),
                charge_date=charge_date,
                amount_agorot=-charged,
                original_amount_agorot=-amount if amount != charged else None,
                description=clean(r[cols["merchant"]]),
                category_hint=clean(r[cols["branch"]]) or None,
                installment_no=inst_no,
                installments_total=inst_total,
                is_foreign='חו"ל' in ttype,
                is_recurring="הוראת קבע" in ttype,
                kind="refund" if charged < 0 or "זיכוי" in ttype else "expense",
                notes=notes or None,
            )
        )
    if result.statement_total_agorot is not None:
        parsed = sum(-t.amount_agorot for t in result.transactions)
        if abs(parsed - result.statement_total_agorot) > 1:
            raise ParseError(
                f"total mismatch: rows {parsed / 100:.2f} vs file {result.statement_total_agorot / 100:.2f}"
            )
    return result
