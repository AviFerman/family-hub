---
name: new-parser
description: Recipe for adding a parser for a bank or credit-card export file (Excel/CSV/PDF) to backend/app/ingest, with anonymized fixtures and tests. Use when a new file format or issuer must be supported.
---

# Adding a file parser

1. **Fixture first**: get a real export from the owner, then create an **anonymized** copy in
   `backend/tests/fixtures/ingest/<source>/` — replace names, card numbers (keep last 4 as `0000`),
   account numbers, ID numbers and merchant names that identify people. Keep the exact layout,
   header rows, encodings (often `cp1255` / UTF-8 BOM), date formats and Hebrew column titles.
   Never commit the original.
2. **Parser** in `backend/app/ingest/<source>.py`:
   - `detect(path) -> bool` — cheap signature check (header text / sheet names).
   - `parse(path) -> list[RawTransaction]` — returns normalized rows: `date`, `charge_date`,
     `amount_agorot` (negative = expense), `currency`, `original_amount`, `merchant_raw`,
     `card_last4`, `installments` (n / total), `is_foreign`, `source`.
   - Handle: summary/total rows, multi-sheet workbooks, foreign-currency sections, installments ("תשלום 2 מתוך 6"),
     refunds (credits), pending vs. charged.
3. **Register** it in `backend/app/ingest/registry.py` so upload auto-detection finds it.
4. **Dedup key**: `(source, card_last4, date, amount_agorot, merchant_raw, installment_no)`.
5. **Tests**: `backend/tests/ingest/test_<source>.py` — row count, totals match the file's own total row,
   one refund, one installment, one foreign transaction.
6. Update the supported-sources table in `docs/INTEGRATIONS.md`.
