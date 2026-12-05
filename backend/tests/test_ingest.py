"""Parser tests on synthetic fixtures that copy the real export layouts (tests/fixtures/make_fixtures.py)."""

from datetime import date
from pathlib import Path

import pytest

from app.ingest import base, registry
from app.ingest.base import ParseError

FIX = Path(__file__).parent / "fixtures" / "ingest"


@pytest.mark.parametrize(
    ("name", "parser"),
    [
        ("isracard.xlsx", "isracard"),
        ("amex.xlsx", "isracard"),
        ("max.xlsx", "max"),
        ("cal_poalim.xlsx", "cal_poalim"),
        ("poalim_card_totals.xlsx", "poalim_card_totals"),
        ("hapoalim.pdf", "hapoalim"),
    ],
)
def test_detect(name: str, parser: str) -> None:
    mod = registry.detect(FIX / name)
    assert mod is not None and mod.__name__.endswith(parser)


def test_unknown_files(tmp_path: Path) -> None:
    txt = tmp_path / "x.txt"
    txt.write_text("hello")
    assert registry.detect(txt) is None
    with pytest.raises(ParseError):
        registry.parse_file(txt)


def test_isracard_sections_and_total() -> None:
    r = registry.parse_file(FIX / "isracard.xlsx")
    assert r.source == "isracard" and r.account_ref == "1111"
    pending = [t for t in r.transactions if t.status == "pending"]
    assert len(pending) == 2
    cycle = [t for t in r.transactions if t.status == "posted" and t.charge_date == date(2027, 1, 2)]
    assert -sum(t.amount_agorot for t in cycle) == r.statement_total_agorot
    refund = next(t for t in r.transactions if t.description == "רשת אופנה לדוגמה")
    assert refund.kind == "refund" and refund.amount_agorot == 8990
    foreign = next(t for t in r.transactions if t.description == "AMAZON MKTPLACE")
    assert foreign.is_foreign and foreign.original_currency == "USD" and foreign.amount_agorot == -19112
    discount = next(t for t in r.transactions if "נעליים" in t.description)
    assert discount.amount_agorot == -28587 and discount.original_amount_agorot == -30092
    assert next(t for t in r.transactions if "סלקום" in t.description).is_recurring
    outside = next(t for t in r.transactions if t.description == "שירות לדוגמה")
    assert outside.charge_date == date(2026, 12, 3)


def test_amex_installments() -> None:
    r = registry.parse_file(FIX / "amex.xlsx")
    assert r.source == "amex" and r.account_ref == "5555"
    t = next(t for t in r.transactions if "כללית" in t.description)
    assert (t.installment_no, t.installments_total) == (2, 2)
    assert t.amount_agorot == -52500 and t.original_amount_agorot == -105073


def test_max() -> None:
    r = registry.parse_file(FIX / "max.xlsx")
    assert r.account_ref == "2222" and len(r.transactions) == 4
    spotify = next(t for t in r.transactions if t.description == "SPOTIFY")
    assert spotify.is_foreign and spotify.original_currency == "USD" and spotify.category_hint
    refund = next(t for t in r.transactions if t.kind == "refund")
    assert refund.amount_agorot == 5990
    inst = next(t for t in r.transactions if t.installment_no)
    assert (inst.installment_no, inst.installments_total) == (1, 3)


def test_cal_poalim() -> None:
    r = registry.parse_file(FIX / "cal_poalim.xlsx")
    assert r.source == "cal" and r.account_ref == "3333"
    assert r.statement_total_agorot == 62100
    assert all(t.charge_date == date(2026, 10, 2) for t in r.transactions)
    assert next(t for t in r.transactions if t.installment_no).installments_total == 3


def test_card_totals() -> None:
    r = registry.parse_file(FIX / "poalim_card_totals.xlsx")
    assert not r.transactions and len(r.card_totals) == 6
    assert {c.card_last4 for c in r.card_totals} == {"4444", "3333"}


def test_hapoalim_pdf() -> None:
    r = registry.parse_file(FIX / "hapoalim.pdf")
    assert r.account_ref == "acct-3456" and len(r.transactions) == 12
    by_desc = {t.description: t for t in r.transactions}
    assert by_desc["בנהפ בקרה ותשל"].kind == "fee"
    assert by_desc['ישראכרט בע"מ'].kind == "card_settlement"
    assert by_desc["אמריקן אקספרס"].kind == "refund"  # credit from a card company
    assert by_desc["פועלים-משכנתא"].kind == "loan"
    assert by_desc["משכורת"].kind == "income" and by_desc["משכורת"].amount_agorot == 1_450_000
    assert by_desc["חברת חשמל"].kind == "expense"


def test_hapoalim_balance_break(tmp_path: Path, monkeypatch) -> None:
    from app.ingest import hapoalim

    real = hapoalim.to_agorot
    calls = {"n": 0}

    def tampered(value):  # corrupt the 5th amount we read
        calls["n"] += 1
        return real(value) + (100 if calls["n"] == 5 else 0)

    monkeypatch.setattr(hapoalim, "to_agorot", tampered)
    with pytest.raises(ParseError, match="balance break"):
        hapoalim.parse(FIX / "hapoalim.pdf")


def test_dedup_key_stable_and_distinct() -> None:
    a = registry.parse_file(FIX / "isracard.xlsx").transactions
    b = registry.parse_file(FIX / "isracard.xlsx").transactions
    assert [t.dedup_key for t in a] == [t.dedup_key for t in b]
    assert len({t.dedup_key for t in a}) == len(a)


def test_helpers() -> None:
    assert base.to_agorot("₪ 2,522.80") == 252280
    assert base.to_agorot("160₪") == 16000
    assert base.to_agorot(-19.9) == -1990
    with pytest.raises(ParseError):
        base.to_agorot("abc")
    assert base.parse_date("04.12.26") == date(2026, 12, 4)
    assert base.parse_date("02-12-2026") == date(2026, 12, 2)
    with pytest.raises(ParseError):
        base.parse_date("yesterday")
    assert base.currency_code("$") == "USD"
    assert base.installments("תשלום 3 מתוך 12") == (3, 12)
    assert base.installments("רגילה") == (None, None)
    assert base.clean("‫שלום\nעולם‬") == "שלום עולם"
