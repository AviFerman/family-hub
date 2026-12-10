# Family Hub

Private, self-hosted family assistant: AI agents + Hebrew dashboard + WhatsApp/email notifications.
**Goal: reduce expenses and make daily life easier.**

- 💳 Finance (paused — see [docs/ROADMAP.md](docs/ROADMAP.md)) — credit cards (Isracard/Amex, Max, Cal) + Bank Hapoalim uploads, categories, suspicious/irregular charges, saving tips
- 🚗 Vehicles, 🛡️ insurance, 💡 utilities & providers
- 📧 Outlook email and 📱 Android SMS digests (**OTPs are never processed**)
- ⏰ Reminders you must acknowledge, 📅 calendar
- 💼 Java job search (Backend / Team Lead / Project Manager)
- 🩺 Health: appointments, medications, doctors' summaries (extra-protected)

Runs on `aviserver` in Docker (dashboard :8510, API :8511) behind Tailscale.

| Doc | |
|---|---|
| [CLAUDE.md](CLAUDE.md) | Rules and context for Claude |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | Components, data flow, schedules |
| [docs/SECURITY.md](docs/SECURITY.md) | OTP policy, secrets, exposure, health data |
| [docs/DATA_MODEL.md](docs/DATA_MODEL.md) | Tables |
| [docs/AGENTS.md](docs/AGENTS.md) | Agents, models, AI budget |
| [docs/INTEGRATIONS.md](docs/INTEGRATIONS.md) | WhatsApp, Outlook, SMS, scrapers, job sources |
| [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) | Server setup step by step |
| [docs/DEVELOPMENT_WORKFLOW.md](docs/DEVELOPMENT_WORKFLOW.md) | PR + diff approval |
| [docs/ROADMAP.md](docs/ROADMAP.md) | Phases |
