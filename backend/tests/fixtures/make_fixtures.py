"""Generate synthetic test fixtures that mimic the real export layouts.

All names, numbers, merchants and amounts here are invented; only the *layout* (sheet titles, section
titles, header rows, column order, date formats, PDF column positions) copies the real files.
Run:  uv run python tests/fixtures/make_fixtures.py
"""

from __future__ import annotations

import datetime as dt
from pathlib import Path

import openpyxl

OUT = Path(__file__).parent / "ingest"
OWNER = "ישראל ישראלי"
ACCOUNT = "170-123456"


def _save(wb: openpyxl.Workbook, name: str) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    wb.save(OUT / name)


def isracard(name: str, card_title: str, rows_pending, rows_cycle, rows_outside) -> None:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "פירוט עסקאות"
    ws.append([])
    ws.append([None, "פירוט עסקאות", "ינואר 2027"])
    ws.append([])
    ws.append([])
    total = round(sum(r[4] for r in rows_cycle), 2)
    ws.append([None, f"‫{card_title}‬", f"₪ {total:,.2f}"])
    ws.append([None, f"על שם {OWNER}", "לחיוב ב-02.01"])
    ws.append([])
    ws.append([None, "מסגרת:", "₪ 20,000", "נותר לניצול:", "₪ 15,000", "‫*החיוב אינו סופי‬"])
    ws.append([])
    ws.append([])
    ws.append([])
    ws.append([None, "עסקאות שטרם נקלטו"])
    ws.append([None, "תאריך רכישה", "שם בית עסק", "סכום עסקה", "מטבע עסקה"])
    for r in rows_pending:
        ws.append([None, *r])
    ws.append([None, 'סה"כ עסקאות שטרם נקלטו', round(sum(r[2] for r in rows_pending), 2), "₪"])
    ws.append([])
    ws.append([])
    ws.append([None, "עסקאות למועד חיוב"])
    ws.append(
        [
            None,
            "תאריך רכישה",
            "שם בית עסק",
            "סכום עסקה",
            "מטבע עסקה",
            "סכום חיוב",
            "מטבע חיוב",
            "מס' שובר",
            "פירוט נוסף",
        ]
    )
    for r in rows_cycle:
        ws.append([None, *r])
    ws.append([None, 'סה"כ לחיוב החודש בכרטיס בש"ח', None, None, total, "₪"])
    if rows_outside:
        ws.append([])
        ws.append([])
        ws.append([None, "עסקאות בחיוב מחוץ למועד"])
        ws.append(
            [
                None,
                "תאריך רכישה",
                "שם בית עסק",
                "סכום עסקה",
                "מטבע עסקה",
                "סכום חיוב",
                "מטבע חיוב",
                "מס' שובר",
                "פירוט נוסף",
                "חיוב בחשבון הבנק",
            ]
        )
        for r in rows_outside:
            ws.append([None, *r])
    ws.append([])
    ws.append([None, "עסקאות שבוצעו וטרם נקלטו - אלו עסקאות שבוצעו ועדיין לא נקלטו במערכת"])
    _save(wb, name)


def max_file() -> None:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "עסקאות במועד החיוב"
    ws.append(["כל המשתמשים (1)"])
    ws.append(["כל הכרטיסים (1)"])
    ws.append(["01/2027"])
    ws.append(
        [
            "תאריך עסקה",
            "שם בית העסק",
            "קטגוריה",
            "4 ספרות אחרונות של כרטיס האשראי",
            "סוג עסקה",
            "סכום חיוב",
            "מטבע חיוב",
            "סכום עסקה מקורי",
            "מטבע עסקה מקורי",
            "תאריך חיוב",
            "הערות",
            "תיוגים",
            "מועדון הנחות",
            "מפתח דיסקונט",
            "אופן ביצוע ההעסקה",
            'שער המרה ממטבע מקור/התחשבנות לש"ח',
        ]
    )
    rows = [
        [
            "02-12-2026",
            "רמי לוי שיווק השקמה",
            "מזון וצריכה",
            "2222",
            "רגילה",
            412.3,
            "₪",
            412.3,
            "₪",
            "03-01-2027",
            None,
            None,
            None,
            None,
            "כרטיס פיזי",
            None,
        ],
        [
            "05-12-2026",
            "SPOTIFY",
            "פנאי, בידור וספורט",
            "2222",
            "רגילה",
            23.9,
            "₪",
            6.5,
            "$",
            "03-01-2027",
            None,
            None,
            None,
            None,
            "אינטרנט",
            3.677,
        ],
        [
            "09-12-2026",
            "ספורט דיפו",
            "פנאי, בידור וספורט",
            "2222",
            "תשלומים",
            150,
            "₪",
            450,
            "₪",
            "03-01-2027",
            "תשלום 1 מתוך 3",
            None,
            None,
            None,
            "כרטיס פיזי",
            None,
        ],
        [
            "11-12-2026",
            "ספורט דיפו",
            "פנאי, בידור וספורט",
            "2222",
            "זיכוי",
            -59.9,
            "₪",
            -59.9,
            "₪",
            "03-01-2027",
            None,
            None,
            None,
            None,
            "כרטיס פיזי",
            None,
        ],
    ]
    for r in rows:
        ws.append(r)
    ws.append([])
    ws.append(["סך הכל"])
    ws.append([f"{round(sum(r[5] for r in rows), 2)}₪"])
    _save(wb, "max.xlsx")


def cal_poalim() -> None:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = f"הפועלים {ACCOUNT}"
    rows = [
        [dt.datetime(2026, 9, 28), "מוסך הדוגמה", 236, 236, "רגילה", "רכב ותחבורה"],
        [dt.datetime(2026, 9, 25), "פיצה לדוגמה", 43, 43, "רגילה", "מסעדות"],
        [dt.datetime(2026, 9, 20), "קפה גבעת השקד", 42, 42, "רגילה", "מסעדות"],
        [dt.datetime(2026, 9, 13), "חנות מחשבים", 900, 300, "תשלומים", "מחשבים", "תשלום 1 מתוך 3"],
    ]
    total = sum(r[3] for r in rows)
    ws.append([f"פירוט עסקאות לחשבון הפועלים {ACCOUNT} לכרטיס מאסטרקארד זהב עסקי המסתיים ב-3333"])
    ws.merge_cells("A2:G2")
    ws.append([])
    ws.append([f"עסקאות לחיוב ב-02/10/2026: {total:.2f} ₪"])
    ws.append(["תאריך\nעסקה", "שם בית עסק", "סכום\nעסקה", "סכום\nחיוב", "סוג\nעסקה", "ענף", "הערות"])
    for r in rows:
        ws.append(r)
    ws.append([])
    ws.append(["את המידע המלא על כל עסקה אפשר למצוא באתר"])
    _save(wb, "cal_poalim.xlsx")


def card_totals() -> None:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = f"פועלים כאל {ACCOUNT}"
    ws.append([f"פירוט חיובים בבנק לחשבון פועלים כאל {ACCOUNT} נכון לתאריך 05/12/2026"])
    ws.append(["תאריך\nחיוב", "כרטיס", "סכום", "מטבע"])
    for month in (12, 11, 10):
        ws.append([dt.datetime(2026, month, 2), "ויזה 4444", 17.9, "₪"])
        ws.append([dt.datetime(2026, month, 2), "מאסטרקארד 3333", 100 + month, "₪"])
    _save(wb, "poalim_card_totals.xlsx")


# ---------- Hapoalim PDF ----------


def _visual(text: str) -> str:
    """Logical Hebrew → visual order, as the bank's PDF stores it (letters and word order reversed)."""
    words = [w[::-1] if any("\u0590" <= ch <= "\u05ff" for ch in w) else w for w in text.split()]
    return " ".join(reversed(words))


def hapoalim_pdf() -> None:
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.pdfgen import canvas

    font = next(
        p
        for p in (
            Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
            Path("/usr/share/fonts/TTF/DejaVuSans.ttf"),
        )
        if p.exists()
    )
    pdfmetrics.registerFont(TTFont("DejaVu", str(font)))

    # newest first; (date, description, debit, credit)
    movements = [
        ("03/12/2026", "בנהפ בקרה ותשל", 12.0, None),
        ("03/12/2026", "אמריקן אקספרס", None, 19.9),
        ("02/12/2026", "מקס איט פיננסי", 300.0, None),
        ("02/12/2026", 'ישראכרט בע"מ', 1250.4, None),
        ("02/12/2026", "כאל", 66.0, None),
        ("02/12/2026", "זיכוי מבנק אחר", None, 500.0),
        ("01/12/2026", 'הו"ק הלוואה', 410.25, None),
        ("01/12/2026", "פועלים-משכנתא", 2900.0, None),
        ("30/11/2026", "משכורת", None, 14500.0),
        ("29/11/2026", "העברה לחשבון", 1000.0, None),
        ("28/11/2026", "רווחה-מ. ספורט", 120.0, None),
        ("27/11/2026", "חברת חשמל", 389.6, None),
    ]
    balance = 3200.0
    rows = []
    for d, desc, debit, credit in movements:
        rows.append((d, desc, debit, credit, balance))
        balance = round(balance + (debit or 0) - (credit or 0), 2)  # walk back in time

    OUT.mkdir(parents=True, exist_ok=True)
    c = canvas.Canvas(str(OUT / "hapoalim.pdf"), pagesize=A4)
    width, height = A4

    def header(y: float) -> float:
        c.setFont("DejaVu", 8)
        c.drawString(14, height - 20, "06/12/2026")
        c.drawString(71, height - 20, "bankhapoalim.co.il")
        c.drawString(168, height - 20, "*2407 / 03-0000000")
        c.setFont("DejaVu", 9)
        for x, t in ((568, "שם"), (538, "חשבון"), (120, "חשבון"), (60, "סניף"), (20, "בנק")):
            c.drawString(x, height - 40, _visual(t))
        c.drawString(26, height - 48, "12")
        c.drawString(63, height - 48, "170")
        c.drawString(113, height - 48, "123456")
        c.drawString(487, height - 49.5, _visual(OWNER))
        c.drawString(479, height - 70, _visual("תנועות בחשבון"))
        c.drawString(459, height - 90, "05/11/2026 - 05/12/2026")
        y = height - 105
        for x, t in (
            (552, "תאריך"),
            (470, "פעולה"),
            (251, "חובה"),
            (191, "זכות"),
            (126, "יתרה"),
            (92, 'בש"ח'),
        ):
            c.drawString(x, y, _visual(t))
        return y - 18

    y = header(height)
    for i, (d, desc, debit, credit, bal) in enumerate(rows):
        if i == 7:
            c.showPage()
            y = header(height)
        c.setFont("DejaVu", 9)
        c.drawString(528, y, d)
        c.drawRightString(520, y, _visual(desc))
        if debit is not None:
            c.drawRightString(272, y, f"{debit:,.2f}")
        if credit is not None:
            c.drawRightString(212, y, f"{credit:,.2f}")
        c.drawRightString(150, y, f"₪{bal:,.2f}")
        c.drawString(12, y + 2, "2" if debit is not None else "1")
        y -= 26
    c.save()


def main() -> None:
    isracard(
        "isracard.xlsx",
        "ישראכרט פלטינום - 1111",
        rows_pending=[["04.12.26", "שופרסל דיל", 159.1, "₪"], ["04.12.26", "מאפיית הדוגמה", 45, "₪"]],
        rows_cycle=[
            ["04.12.26", 'סלקום ישראל בע"מ', 120.5, "₪", 120.5, "₪", "900000001", "הוראת קבע"],
            ["03.12.26", "אושר עד", 705.19, "₪", 705.19, "₪", "900000002", None],
            ["01.12.26", "חנות נעליים לדוגמה", 300.92, "₪", 285.87, "₪", "900000003", "הנחה ₪15.05"],
            ["30.11.26", "AMAZON MKTPLACE", 52.4, "$", 191.12, "₪", "900000004", None],
            ["28.11.26", "רשת אופנה לדוגמה", -89.9, "₪", -89.9, "₪", "900000005", None],
        ],
        rows_outside=[["29.11.26", "שירות לדוגמה", -19.9, "₪", -19.9, "₪", "900000006", None, "03.12.26"]],
    )
    isracard(
        "amex.xlsx",
        "אמריקן אקספרס זהב - 5555",
        rows_pending=[["04.12.26", "NETFLIX.COM", 14.08, "₪"]],
        rows_cycle=[
            [
                "05.11.26",
                "שרותי בריאות כללית",
                1050.73,
                "₪",
                525,
                "₪",
                "900000011",
                "תשלום 2 מתוך 2\nתשלום אחרון",
            ],
            ["19.10.26", "ביטוח חובה לדוגמה", 1438, "₪", 119.83, "₪", "900000012", "תשלום 3 מתוך 12"],
        ],
        rows_outside=[],
    )
    max_file()
    cal_poalim()
    card_totals()
    hapoalim_pdf()
    print("fixtures written to", OUT)


if __name__ == "__main__":
    main()
