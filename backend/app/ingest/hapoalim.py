"""Bank Hapoalim current account — "תנועות בחשבון" PDF from bankhapoalim.co.il.

The PDF stores Hebrew words in visual order (letters reversed), so each Hebrew word is reversed back and
words are read right-to-left. Amounts are assigned to the nearest column header (חובה / זכות / יתרה).
Every row's running balance is checked against the previous one; any break rejects the file.
"""

from __future__ import annotations

import re
from pathlib import Path

from app.ingest.base import Kind, ParseError, ParseResult, RawTransaction, parse_date, to_agorot

_HEB = re.compile(r"[֐-׿]")
_DATE = re.compile(r"^\d{2}/\d{2}/\d{4}$")
_AMOUNT = re.compile(r"^₪?-?[\d,]+\.\d{2}$")
_BIDI = re.compile(r"[‎‏‪-‮⁦-⁩]")

# (substring in description, kind) — first match wins.
_KINDS: list[tuple[str, Kind]] = [
    ("ישראכרט", "card_settlement"),
    ("אמריקן אקספרס", "card_settlement"),
    ("מקס איט", "card_settlement"),
    ("כאל", "card_settlement"),
    ("כרטיסי אשראי", "card_settlement"),
    ("ויזה", "card_settlement"),
    ("משכנתא", "loan"),
    ("הלוואה", "loan"),
    ("בקרה ותשל", "fee"),
    ("עמלה", "fee"),
    ("דמי ניהול", "fee"),
    ("רווחה", "benefit"),
    ("משכורת", "income"),
    ("העברה", "transfer"),
    ("זיכוי", "transfer"),
]


def _logical(word: str) -> str:
    """Visual-order Hebrew word → logical order (digit runs keep their order)."""
    word = _BIDI.sub("", word)
    if not _HEB.search(word):
        return word
    rev = word[::-1]
    return re.sub(r"\d+", lambda m: m.group()[::-1], rev)


def classify(description: str, credit: bool) -> Kind:
    for needle, kind in _KINDS:
        if needle in description:
            if kind == "card_settlement" and credit:
                return "refund"
            return kind
    return "income" if credit else "expense"


def _lines(page) -> list[list[dict]]:
    words = page.extract_words(keep_blank_chars=False)
    lines: list[list[dict]] = []
    for w in sorted(words, key=lambda w: (w["top"], -w["x0"])):
        if lines and abs(lines[-1][0]["top"] - w["top"]) < 3:
            lines[-1].append(w)
        else:
            lines.append([w])
    return lines


def detect(path: Path) -> bool:
    if path.suffix.lower() != ".pdf":
        return False
    import pdfplumber

    with pdfplumber.open(path) as pdf:
        text = " ".join(_logical(w["text"]) for w in pdf.pages[0].extract_words()[:80])
    return "bankhapoalim" in text and "בחשבון" in text and "תנועות" in text


def parse(path: Path) -> ParseResult:
    import pdfplumber

    result = ParseResult(source="hapoalim")
    rows: list[tuple] = []
    with pdfplumber.open(path) as pdf:
        for page in pdf.pages:
            centers: dict[str, float] = {}
            for line in _lines(page):
                texts = [_logical(w["text"]) for w in line]
                # account number: first line with exactly 3 bare numbers (bank, branch, account)
                digits = [t for t in texts if t.isdigit()]
                if result.account_ref is None and len(digits) == 3 and not any(_DATE.match(t) for t in texts):
                    result.account_ref = "acct-" + max(digits, key=len)[-4:]
                    continue
                if "חובה" in texts and "זכות" in texts:
                    for w, t in zip(line, texts, strict=True):
                        for col in ("חובה", "זכות", "יתרה"):
                            if t.startswith(col):
                                centers[col] = (w["x0"] + w["x1"]) / 2
                    if "יתרה" not in centers:
                        raise ParseError("balance column header not found")
                    continue
                date_words = [w for w in line if _DATE.match(w["text"])]
                if not centers or not date_words or date_words[0]["x0"] < page.width * 0.7:
                    continue
                date_x = date_words[0]["x0"]
                desc_words = [w for w in line if centers["חובה"] + 40 < w["x0"] < date_x]
                description = " ".join(
                    _logical(w["text"]) for w in sorted(desc_words, key=lambda w: -w["x0"])
                )
                debit = credit = balance = None
                for w in line:
                    if not _AMOUNT.match(w["text"]):
                        continue
                    cx = (w["x0"] + w["x1"]) / 2
                    col = min(centers, key=lambda k: abs(centers[k] - cx))
                    value = to_agorot(w["text"])
                    if col == "חובה":
                        debit = value
                    elif col == "זכות":
                        credit = value
                    else:
                        balance = value
                if balance is None or (debit is None) == (credit is None):
                    raise ParseError(f"unreadable row on page {page.page_number}: {description!r}")
                rows.append((parse_date(date_words[0]["text"]), description, debit, credit, balance))

    if not rows:
        raise ParseError("no account movements found")
    # Rows are newest first: balance[i] == balance[i+1] - debit[i] + credit[i]
    for i in range(len(rows) - 1):
        _, desc, debit, credit, bal = rows[i]
        expected = rows[i + 1][4] - (debit or 0) + (credit or 0)
        if expected != bal:
            raise ParseError(f"balance break at {rows[i][0]} {desc!r}: expected {expected / 100:.2f}")

    account = result.account_ref or "acct-unknown"
    result.account_ref = account
    for d, desc, debit, credit, bal in rows:
        amount = credit if credit is not None else -debit  # type: ignore[operator]
        result.transactions.append(
            RawTransaction(
                source="hapoalim",
                account_ref=account,
                txn_date=d,
                charge_date=d,
                amount_agorot=amount,
                description=desc,
                kind=classify(desc, credit is not None),
                balance_agorot=bal,
            )
        )
    return result
