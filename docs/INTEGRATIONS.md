# Integrations — setup guides

Credentials are entered only in `deploy/.env` or the dashboard settings page on the server — never in chat, issues or PRs.

## Anthropic (Claude API) — phase 0
1. In the Claude Console create an API key for a workspace dedicated to Family Hub, and set a monthly spend limit (~$20–25).
2. Put it in `deploy/.env` as `ANTHROPIC_API_KEY`.

## Card sites (Isracard/Amex, Max, Cal) — phase 1
- Library: [`israeli-bank-scrapers`](https://github.com/eshaham/israeli-bank-scrapers) in the `scraper` container.
- Login: **password-only** (ID + card 6 digits + password for Isracard/Amex; username + password for Max/Cal).
- If the site requests an OTP → run skipped (`skipped_otp_required`), WhatsApp note suggests a manual Excel upload.
- Credentials are entered in the dashboard → הגדרות → כרטיסי אשראי and stored encrypted (`secrets_vault`).
- Hapoalim-issued cards are scraped via their issuer (Isracard / Max / Cal).

- Daily at 05:30. First run fetches 12 months, later runs the last 45 days (late postings).
- The `scraper` container accepts only the whitelisted login fields per company, so an OTP field can't even be sent.
  It returns only the error *type*, never the site's message, and runs one browser at a time.

### Supported upload formats (דשבורד → העלאות, max 10 MB)
The source is detected from the file content, not its name. The file is deleted right after parsing.

| Source | Where to export | Parser | Notes |
|---|---|---|---|
| Bank Hapoalim — current account (עו"ש) | bankhapoalim.co.il → תנועות בחשבון → PDF or Excel | `ingest/hapoalim.py` | running balance is checked line by line; card settlements are not counted as spending |
| Hapoalim — card debits per card | פירוט חיובים בבנק לחשבון → Excel | `ingest/poalim_card_totals.py` | not transactions: used to detect missing card data ("חסרים נתונים") |
| Cal cards via Hapoalim | פירוט עסקאות לחשבון הפועלים → Excel | `ingest/cal_poalim.py` | total checked against the file's own sum |
| Isracard / Amex | site → פירוט עסקאות → Excel | `ingest/isracard.py` | pending rows replaced once posted; installments and discounts |
| Max | site → עסקאות במועד החיוב → Excel | `ingest/max.py` | Max's own category is used as a hint |

Re-uploading the same file, or overlapping periods, adds no duplicates. Uploads and scraped rows are also de-duplicated against each other.

## WhatsApp Cloud API — phase 1
1. Create a Meta Business account and an app (type *Business*) at developers.facebook.com → add *WhatsApp*.
2. Register a **dedicated phone number** for the bot (not your personal WhatsApp number).
3. Create a permanent System User token with `whatsapp_business_messaging` permission → `WHATSAPP_TOKEN`.
4. Note `WHATSAPP_PHONE_NUMBER_ID`; copy the app secret (App settings → Basic) → `WHATSAPP_APP_SECRET`;
   choose any random `WHATSAPP_VERIFY_TOKEN`.
5. Webhook: callback URL `https://<funnel-host>:8443/webhooks/whatsapp` (Tailscale Funnel below), verify token =
   `WHATSAPP_VERIFY_TOKEN`, subscribe to the `messages` field.
6. Your own number: dashboard → הגדרות → מספר וואטסאפ (international format, e.g. 9725…). Messages from any other number are ignored and never stored.
7. Submit these templates (WhatsApp Manager → Message templates), category **Utility**, language **Hebrew (he)**,
   with exactly these names:

| Name | Body | Buttons |
|---|---|---|
| `anomaly_alert` | `⚠️ חיוב חריג בכרטיס:` <br> `{{1}}` <br> `זה אתה?` | Quick reply: `✅ זה אני`, Quick reply: `⚠️ חשוד` (in this order) |
| `sync_needs_upload` | `הסנכרון של {{1}} ביקש קוד חד-פעמי ולכן דולג. כדי לעדכן, הורד את קובץ האקסל מהאתר והעלה אותו בדשבורד.` | none |

   Sample for `{{1}}` when Meta asks: `חיוב של ₪1,640 בשופרסל דיל — פי 4.5 מהרגיל` / `ישראכרט`.
   Replies to the buttons arrive at the webhook and update the alert in the dashboard. Free-form text is sent only
   inside the 24-hour window after you reply. Quiet hours (default 22:00–07:00, editable in הגדרות) hold alerts until morning.

## Tailscale Funnel (only the WhatsApp webhook is public) — phase 1
Meta must reach the webhook over public HTTPS. Funnel publishes **only this one path**, on its own port, so the
dashboard (`tailscale serve` on 443) stays tailnet-only:
```bash
sudo tailscale funnel --bg --https=8443 --set-path=/webhooks/whatsapp http://127.0.0.1:8511/webhooks/whatsapp
tailscale funnel status
```
Funnel must be allowed for the node in the tailnet policy (admin console → Access controls, `funnel` node attribute).
Every webhook call is checked against `X-Hub-Signature-256`; unsigned or wrongly signed calls get 403.
(Alternative: a Cloudflare Tunnel with ingress for `/webhooks/whatsapp` → `http://localhost:8511` only.)

## Microsoft Graph (Outlook mail + calendar) — phase 3
1. portal.azure.com → *App registrations* → New: name `family-hub`, accounts: *personal Microsoft accounts and org* (as fits your mailbox).
2. Platform: *Mobile and desktop*, enable public client flows (device-code login, no secret needed).
3. Delegated permissions: `Mail.Read`, `Mail.Send`, `Calendars.ReadWrite`, `offline_access`, `User.Read`.
4. Put `GRAPH_CLIENT_ID` and `GRAPH_TENANT` (`consumers` or tenant id) in `.env`.
5. Dashboard → הגדרות → חיבור Outlook runs the device-code login once; the refresh token is stored encrypted.

## Android SMS — phase 4
1. Install Tailscale on the phone and join the tailnet.
2. Install **SMS Gateway for Android** (`capcom6/android-sms-gateway`, F-Droid/GitHub release).
3. Local mode → Webhooks → `sms:received` → `http://<server-tailscale-ip>:8511/webhooks/sms`, header `X-Webhook-Secret: <SMS_WEBHOOK_SECRET>`.
4. Add the phone-side filter (drop messages containing: קוד אימות, סיסמה חד פעמית, קוד חד פעמי, code, OTP, verification).
5. Send yourself a test OTP-like SMS and confirm it never appears (DEPLOYMENT.md check).

## Job sources — phase 6
| Source | Method |
|---|---|
| LinkedIn / AllJobs / Drushim job-alert emails | parsed from Outlook (most reliable) |
| AllJobs, Drushim, JobMaster | public search pages / RSS, low rate |
| Company career pages | Comeet, Greenhouse, Lever public JSON APIs |
| LinkedIn | public guest job search only, no login, few requests per run, can be disabled; may be blocked (terms forbid scraping) |
