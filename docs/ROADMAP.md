# Roadmap

One PR per phase; the owner reviews every diff before merge.

| # | Phase | Contents | Status |
|---|---|---|---|
| 0 | Foundation | Docs + Claude files, Compose skeleton (postgres, redis, api, worker, dashboard, scraper stub), `/health`, RTL dashboard shell, OTP filter + tests, CI, PR template | **in review** |
| 1 | Finance MVP | Hapoalim upload parser, Isracard/Amex/Max/Cal scrapers (password-only), categorizer, anomaly agent + immediate WhatsApp alert, Finance page | next |
| 2 | Notifications & reminders | WhatsApp Cloud API + email, acknowledgement ladder, 07:00 daily brief | |
| 3 | Outlook | Microsoft Graph email + calendar agents | |
| 4 | SMS | Android SMS Gateway setup, SMS agent | |
| 5 | Assets, insurance, utilities | Vehicles, policies, providers & bills, recommendations | |
| 6 | Job search | Sources (Outlook alerts, AllJobs, Drushim, JobMaster, career pages, LinkedIn guest search), CV upload, scoring, top-3 in brief | |
| 7 | Health | Encrypted tables, second unlock, appointments, medications, medical PDF extraction | |
| 8 | Insights & polish | Monthly reports, saving tips, UI polish, second user (wife) | |

## Owner to-dos before each phase
- **Phase 1**: sample exports (Hapoalim + each card) for anonymized fixtures; card-site usernames/passwords entered on the server (never in chat).
- **Phase 2**: Meta Business account + WhatsApp Cloud API number; Cloudflare account for the tunnel.
- **Phase 3**: Azure app registration (see `docs/INTEGRATIONS.md`).
- **Phase 4**: install SMS Gateway for Android, Tailscale on the phone.
- **Phase 6**: upload CV; list of target companies.
