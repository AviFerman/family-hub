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

### Supported upload formats
| Source | Format | Parser | Phase |
|---|---|---|---|
| Bank Hapoalim — current account | Excel (.xlsx) export | `ingest/hapoalim.py` | 1 |
| Isracard / Amex | Excel export | `ingest/isracard.py` | 1 |
| Max | Excel export | `ingest/max.py` | 1 |
| Cal | Excel export | `ingest/cal.py` | 1 |

## WhatsApp Cloud API — phase 2
1. Create a Meta Business account and an app (type *Business*) at developers.facebook.com → add *WhatsApp*.
2. Register a **dedicated phone number** for the bot (not your personal WhatsApp number).
3. Create a permanent System User token with `whatsapp_business_messaging` permission → `WHATSAPP_TOKEN`.
4. Note `WHATSAPP_PHONE_NUMBER_ID`; set `WHATSAPP_APP_SECRET` and choose `WHATSAPP_VERIFY_TOKEN`.
5. Webhook URL: `https://<tunnel-host>/webhooks/whatsapp` (Cloudflare Tunnel below), subscribe to `messages`.
6. Message templates (Hebrew) to submit for approval: `reminder_ack`, `anomaly_alert`, `daily_brief`, `health_generic`.
   Inside a 24-hour conversation window free-form interactive messages are used.

## Cloudflare Tunnel (only the WhatsApp webhook is public) — phase 2
```bash
cloudflared tunnel create family-hub
# ingress: only /webhooks/whatsapp → http://localhost:8511 ; everything else → http_status:404
```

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
