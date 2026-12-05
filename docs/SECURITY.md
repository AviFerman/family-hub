# Security & privacy

## 1. OTP policy (hard requirement)
The system must **not access, store, display, forward or send to AI** any one-time password.

Enforcement layers:
1. **On the phone** — SMS Gateway for Android filter rules drop messages matching OTP keywords before they are sent.
2. **At ingress** — `backend/app/security/otp_filter.py` is the first call for every SMS, email and scraper
   message. Matching messages are discarded in memory; only an anonymous counter is incremented.
3. **Scrapers** — password-only login. If a card site requests an OTP, the run stops and is marked
   `skipped_otp_required`; the owner gets a WhatsApp note suggesting a manual Excel upload.
   The system never reads, waits for or relays the code.
4. **Tests** — `backend/tests/test_otp_filter.py` holds Hebrew and English OTP examples that must all be blocked,
   plus normal messages that must pass. CI fails if any case fails or coverage of the module drops below 100%.

Detection (fail-closed):
- Strong phrases alone → OTP (e.g. "סיסמה חד פעמית", "קוד אימות", "one-time password", "OTP", "2FA").
- Weak phrase ("קוד", "code", "PIN", "סיסמה") **and** a 4–8 digit code (also `123-456`, `12 34 56`) → OTP.
- Android SMS-retriever format (`<#>` prefix) → OTP.
- Sender on the configurable blocklist → OTP.
Side effect: a promo SMS like "קוד הנחה 4521" is also dropped. This is intentional — false positives are acceptable, leaks are not.

## 2. Secrets
- Only in `deploy/.env` on aviserver (`chmod 600`, owner-only). Template: `deploy/.env.example`.
- Card-site passwords and the Microsoft Graph refresh token are stored in `secrets_vault`, encrypted with
  Fernet using `MASTER_KEY` from `.env`. Health columns use a separate `HEALTH_KEY`.
- Claude Code is denied reading `.env*`, `secrets/`, `data/`, `backups/` (`.claude/settings.json`).

### Card-site logins (phase 1)
- Entered once in הגדרות, encrypted at once (Fernet, `MASTER_KEY`) and **never shown again**: the API has no
  endpoint that returns them; the page shows only "שמור" and the last sync.
- Only the fields each site needs are accepted (ID + 6 card digits + password, or username + password), checked
  in the API **and** again in the scraper. There is no OTP field anywhere.
- The scraper never logs credentials or site messages: only company, status, row count and duration.
- Without `MASTER_KEY`, saving a login is refused (503) instead of storing it in plain text.

## 3. Login (passkey) and sessions
- WebAuthn passkeys only, no passwords. User verification (Face ID / fingerprint / PIN) is required.
- The first passkey needs `SETUP_TOKEN`; after that, new passkeys can be added only from a logged-in session.
- Challenges live in Redis for 5 minutes and are single-use.
- Session cookie `fh_session`: random 256-bit token, `HttpOnly`, `SameSite=Strict`, `Secure` on HTTPS, 30 days.
  Only its SHA-256 is stored (`auth_sessions`), so a database leak can't be replayed as a login.
- Every page and `/api/*` call without a valid session is sent to `/login` / gets 401.
- Implementation note: the plan named Auth.js; the passkey logic lives in the FastAPI backend instead
  (`webauthn` library), so the API is the single place that checks sessions.

## 4. Uploaded files
- `.xlsx`, `.xls`, `.pdf` only, ≤ 10 MB, saved under `/data/uploads` (mode 700 dir, 600 file, outside any web root),
  parsed by the worker, then **deleted** whether parsing worked or not. Only the parsed transactions remain.
- Parse errors show a Hebrew message; internal errors show a generic text and log no file contents.

## 5. Network exposure
| Surface | Exposure |
|---|---|
| Dashboard :8510, API :8511 | bound to 127.0.0.1; reached through `tailscale serve` (HTTPS, tailnet only) |
| Postgres, Redis, scraper | Docker-internal network only |
| `POST /webhooks/whatsapp` | public via Tailscale Funnel (only this path, port 8443), verified with Meta `X-Hub-Signature-256` (HMAC-SHA256 with `WHATSAPP_APP_SECRET`); only the owner's number is acted on, other messages are dropped unstored |
| SMS webhook | over Tailscale only, with a shared secret header |

## 6. Health data
- Column-level encryption (`HEALTH_KEY`), dashboard requires a second passkey unlock (5-minute window).
- WhatsApp/email only ever say "יש לך תזכורת בריאות אחת" — details only on the dashboard.
- Full content may be sent to Claude for summaries (owner's decision); never logged.

## 7. AI data
- Owner decision: full content may be sent to the Claude API, **except OTPs** (never).
- Prompts and responses are not logged; `agent_runs` stores only tokens, cost, status and duration.

## 8. Logging
Structured JSON logs. Never log message bodies, transaction descriptions with card numbers, ID numbers,
health details or tokens. Use IDs.

## 9. Backups
Nightly `deploy/backup.sh`: `pg_dump` → `restic` (encrypted) to an off-server repository. Monthly restore test.

## 10. Dependencies
`npm audit` reports high-severity issues in Puppeteer's browser-download, proxy and FTP helpers (pulled in by `israeli-bank-scrapers`). They are accepted: the scraper image installs with `--ignore-scripts` and `PUPPETEER_SKIP_DOWNLOAD`, uses Debian's Chromium, has no proxy or FTP use, and runs on the internal network only. Re-check on each `israeli-bank-scrapers` upgrade.

## 11. Threat model (short)
| Threat | Mitigation |
|---|---|
| Server compromise leaks bank credentials | No bank credentials exist (upload-only); card passwords encrypted; master key separate from DB backups |
| OTP abuse / account takeover | OTPs never processed (3 layers) |
| Exposed dashboard | Tailscale only + passkey login |
| Forged WhatsApp webhook | Signature verification, single public path, owner number only |
| Stolen session cookie | HttpOnly + SameSite=Strict + Secure, tailnet only, logout deletes the server session |
| Malicious uploaded file | Parsing in worker, size limits, no macros executed (openpyxl read-only), files stored outside web root |
| Prompt injection via email/SMS | Agents get only narrow DB tools; outputs are validated Pydantic objects; no agent can send money, emails to third parties, or delete data |
