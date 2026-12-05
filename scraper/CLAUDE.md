# Scraper — conventions

- Node 22 service, **internal only** (no published port). Called by the backend worker over the Docker network.
- Phase 1 adds `israeli-bank-scrapers` for Isracard, Amex, Max, Cal (Puppeteer/Chromium in the image).
- **Password-only login.** If the site requests an OTP/2FA, abort and return `{ "status": "skipped_otp_required" }`.
  Never implement OTP entry, never read SMS, never wait for a code.
- Credentials are passed per request by the worker (decrypted from `secrets_vault`) and never logged or written to disk.
- Return only normalized transactions; the backend does dedup, categorization and storage.
- Log only company name, status, row count and duration.
