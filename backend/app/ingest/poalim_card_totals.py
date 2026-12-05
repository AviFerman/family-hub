"""Bank Hapoalim "פירוט חיובים בבנק": monthly total per card debited from the account.
Not transactions — used to reconcile card data (sum of a card's charges for a cycle == debited total)."""

from __future__ import annotations

import re
from pathlib import Path

from app.ingest.base import (
    CardTotal,
    ParseResult,
    clean,
    load_xlsx_rows,
    looks_like_date,
    parse_date,
    to_agorot,
)

_TITLE = re.compile(r"^פירוט חיובים בבנק לחשבון")
_CARD = re.compile(r"^(?P<label>.*?)\s*(?P<last4>\d{4})$")


def detect(path: Path) -> bool:
    if path.suffix.lower() not in (".xlsx", ".xls"):
        return False
    rows = load_xlsx_rows(path)[0][1]
    return bool(rows and rows[0] and _TITLE.match(clean(rows[0][0])))


def parse(path: Path) -> ParseResult:
    result = ParseResult(source="hapoalim_card_totals")
    for r in load_xlsx_rows(path)[0][1][1:]:
        if not r or not looks_like_date(r[0]):
            continue
        m = _CARD.match(clean(r[1]))
        if not m:
            continue
        result.card_totals.append(
            CardTotal(
                charge_date=parse_date(r[0]),
                card_label=m.group("label"),
                card_last4=m.group("last4"),
                amount_agorot=to_agorot(r[2]),
            )
        )
    return result
