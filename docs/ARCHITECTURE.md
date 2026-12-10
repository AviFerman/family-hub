# Architecture

## Goal
One private system that **reduces family expenses and makes daily life easier**: finance consolidation and
anomaly detection, vehicles, insurance, utilities, email/SMS digestion, reminders that must be acknowledged,
calendar, job search and health tracking — with a Hebrew dashboard and WhatsApp/email notifications.

## Components
```
Android SMS ─(SMS Gateway app, webhook over Tailscale)─┐
Outlook mail + calendar (Microsoft Graph, polling) ────┤
Card scraper container (Isracard/Amex, Max, Cal) ──────┤
Bank Hapoalim / card Excel-CSV uploads (dashboard) ────┼─► api (FastAPI :8511) ─► PostgreSQL 16 + pgvector
WhatsApp button replies (Tailscale Funnel, 1 path) ───┤          │                     ▲
Job boards / career pages / LinkedIn guest search ─────┘          ▼                     │
                                                   Redis 7 ◄─► worker (arq: agents + cron)
                                                                  │
                                           notify: WhatsApp Cloud API + email (Graph sendMail)
dashboard (Next.js :8510) ◄── REST/JSON ── api
```

| Service | Image / code | Port (host) | Notes |
|---|---|---|---|
| `postgres` | `pgvector/pgvector:pg16` | none | volume `family-hub_pgdata` |
| `redis` | `redis:7-alpine` | none | AOF on |
| `api` | `backend/` | `${BIND_ADDR}:8511` | runs `alembic upgrade head` on start |
| `worker` | `backend/` | none | `arq app.jobs.worker.WorkerSettings` |
| `scraper` | `scraper/` | none | internal only, called by worker; finance only (`COMPOSE_PROFILES=finance`) |
| `dashboard` | `dashboard/` | `${BIND_ADDR}:8510` | Next.js standalone |

`BIND_ADDR` is the server's Tailscale IP, so nothing is reachable from the LAN/Internet except over Tailscale.
The Compose project name is fixed to `family-hub` so it never collides with agent-screener.

## Data flow rules
1. **Ingress → OTP filter → everything else.** `security/otp_filter.py` runs before logging, persistence,
   queueing or AI. Dropped messages leave only a counter (`otp_dropped_total`), no content.
2. **Rules before AI.** Deterministic code handles parsing, dedup, most categorization and statistical anomaly
   checks; Claude is called for the long tail and for writing Hebrew insights.
3. **Agents never send directly.** They write `insights` / `reminders` / `tasks`; the `notify` layer decides
   channel, wording template, quiet hours and escalation.
4. **Acknowledgement ladder** (reminders): WhatsApp with ✅ button → resend after N hours → email →
   pinned red item on dashboard + every daily brief until acknowledged (`reminder_acks`).

## Schedules (Asia/Jerusalem)
| When | Job |
|---|---|
| 05:30 daily | `card_sync` → `categorizer` → `anomaly` |
| every 15 min | `reminders`, `calendar` |
| every 2 h | `email` |
| every 4 h | `jobs` |
| 07:00 daily | `daily_brief` (WhatsApp + email) |
| weekly / monthly | `finance_insights`, `utilities` |
| 02:30 nightly | `deploy/backup.sh` (systemd timer) |

## Why these choices
- **Python backend**: best ecosystem for Excel/PDF parsing (pandas, openpyxl, pdfplumber) and matches agent-screener's use of the Anthropic Python SDK.
- **Postgres + pgvector**: one database for relational finance data and semantic search over emails/documents.
- **arq + Redis**: async-native jobs and cron in the same codebase, simpler than Celery.
- **Next.js + shadcn/ui**: polished, accessible components with first-class RTL support.
- **Separate Node scraper**: `israeli-bank-scrapers` is the maintained library for Israeli card sites and is Node-only.
