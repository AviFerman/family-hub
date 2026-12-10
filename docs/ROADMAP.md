# Roadmap

One PR per phase; the owner reviews every diff before merge.

| # | Phase | Contents | Status |
|---|---|---|---|
| 0 | Foundation | Docs + Claude files, Compose skeleton (postgres, redis, api, worker, dashboard, scraper stub), `/health`, RTL dashboard shell, OTP filter + tests, CI, PR template | done |
| 1 | Finance MVP | Uploads (Hapoalim PDF/Excel, card Excel files), Isracard/Amex/Max/Cal scrapers (password-only), categorizer, anomaly agent, weekly saving tips, **WhatsApp alerts (moved here from phase 2)**, passkey login, Finance / Uploads / Settings pages | done — **paused** (Dec 2026: the card sites block automated logins; `FINANCE_ENABLED=false`) |
| 2 | Notifications & reminders | Email channel, reminders + acknowledgement ladder, 07:00 daily brief (WhatsApp client already in phase 1) | next |
| 3 | Outlook | Microsoft Graph email + calendar agents | |
| 4 | SMS | Android SMS Gateway setup, SMS agent | |
| 5 | Assets, insurance, utilities | Vehicles, policies, providers & bills, recommendations | |
| 6 | Job search | Sources (Outlook alerts, AllJobs, Drushim, JobMaster, career pages, LinkedIn guest search), CV upload, scoring, top-3 in brief | |
| 7 | Health | Encrypted tables, second unlock, appointments, medications, medical PDF extraction | |
| 8 | Insights & polish | Monthly reports, saving tips, UI polish, second user (wife) | |

## Owner to-dos before each phase
- **Phase 1** (after merge): `tailscale serve` HTTPS for the dashboard; register the passkey; card-site logins in הגדרות; Meta Business account + WhatsApp number + the two approved templates (`docs/INTEGRATIONS.md`); Tailscale Funnel for the webhook path; upload a Hapoalim export (12 months on the first import).
- **Phase 2**: email account for outgoing mail.
- **Phase 3**: Azure app registration (see `docs/INTEGRATIONS.md`).
- **Phase 4**: install SMS Gateway for Android, Tailscale on the phone.
- **Phase 6**: upload CV; list of target companies.
