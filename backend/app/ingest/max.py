"""Max (max.co.il) export. Sheets like "עסקאות במועד החיוב" / "עסקאות חו"ל ומט"ח"; header row starts
with "תאריך עסקה"; data until "סך הכל", whose next row holds the total (e.g. "160₪")."""

from __future__ import annotations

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

COLUMNS = {
    "date": ("תאריך עסקה",),
    "merchant": ("שם בית העסק",),
    "category": ("קטגוריה",),
    "last4": ("4 ספרות אחרונות",),
    "type": ("סוג עסקה",),
    "charge": ("סכום חיוב",),
    "charge_currency": ("מטבע חיוב",),
    "orig": ("סכום עסקה מקורי",),
    "orig_currency": ("מטבע עסקה מקורי",),
    "charge_date": ("תאריך חיוב",),
    "notes": ("הערות",),
}


def _header_row(rows: list[tuple]) -> int | None:
    for i, r in enumerate(rows[:15]):
        cells = [clean(c) for c in r]
        if "תאריך עסקה" in cells and any(c.startswith("4 ספרות אחרונות") for c in cells):
            return i
    return None


def detect(path: Path) -> bool:
    if path.suffix.lower() not in (".xlsx", ".xls"):
        return False
    return any(_header_row(rows) is not None for _, rows in load_xlsx_rows(path))


def parse(path: Path) -> ParseResult:
    result = ParseResult(source="max")
    total = 0
    found_total = False
    for title, rows in load_xlsx_rows(path):
        h = _header_row(rows)
        if h is None:
            continue
        cols = header_index(rows[h], COLUMNS)
        foreign_sheet = 'חו"ל' in title or 'מט"ח' in title
        sheet_sum = 0
        for i in range(h + 1, len(rows)):
            r = rows[i]
            first = clean(r[0]) if r else ""
            if first == "סך הכל":
                if i + 1 < len(rows) and rows[i + 1] and rows[i + 1][0] is not None:
                    total += to_agorot(rows[i + 1][0])
                    found_total = True
                break
            if not looks_like_date(r[cols["date"]]):
                continue
            charged = to_agorot(r[cols["charge"]])
            orig = to_agorot(r[cols["orig"]]) if r[cols["orig"]] is not None else charged
            orig_cur = currency_code(r[cols["orig_currency"]])
            notes = clean(r[cols["notes"]]) if "notes" in cols else ""
            ttype = clean(r[cols["type"]])
            inst_no, inst_total = installments(notes)
            last4 = clean(r[cols["last4"]])
            result.account_ref = result.account_ref or last4
            result.transactions.append(
                RawTransaction(
                    source="max",
                    account_ref=last4,
                    txn_date=parse_date(r[cols["date"]]),
                    charge_date=parse_date(r[cols["charge_date"]]) if r[cols["charge_date"]] else None,
                    amount_agorot=-charged,
                    currency=currency_code(r[cols["charge_currency"]]),
                    original_amount_agorot=-orig if (orig != charged or orig_cur != "ILS") else None,
                    original_currency=orig_cur if orig_cur != "ILS" else None,
                    description=clean(r[cols["merchant"]]),
                    category_hint=clean(r[cols["category"]]) or None,
                    installment_no=inst_no,
                    installments_total=inst_total,
                    is_foreign=foreign_sheet or orig_cur != "ILS",
                    is_recurring="הוראת קבע" in ttype or "הוראת קבע" in notes,
                    kind="refund" if charged < 0 or "זיכוי" in ttype else "expense",
                    notes=notes or None,
                )
            )
            sheet_sum += charged
        result.warnings.append(f"{title}: {sheet_sum / 100:.2f}")
    if not result.transactions and not found_total:
        raise ParseError("no Max transactions found")
    if found_total:
        result.statement_total_agorot = total
        parsed = sum(-t.amount_agorot for t in result.transactions)
        if abs(parsed - total) > 1:
            raise ParseError(f"total mismatch: rows {parsed / 100:.2f} vs file {total / 100:.2f}")
    result.warnings.clear()
    return result
