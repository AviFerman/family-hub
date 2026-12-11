# Family Hub — instructions for Claude

Private, self-hosted system for one family (owner: Avi). **Goal: reduce expenses and make daily life easier.**
Runs on the owner's Ubuntu 24.04 server `aviserver` in `~/project/family-hub`, next to an unrelated
project (`~/project/agent-screener`, port 8504) that must never be touched.

Read `docs/ARCHITECTURE.md` before structural changes, `docs/SECURITY.md` before touching any ingestion,
logging, notification or AI code, and `docs/ROADMAP.md` to know which phase is in progress.

## Hard rules (never break these)
1. **OTP messages are never accessed, stored, logged, displayed, forwarded or sent to an AI model.**
   Every SMS / email / scraper message goes through `backend/app/security/otp_filter.py` *first*.
   When unsure whether something is an OTP, drop it (fail closed). Never weaken the filter without
   adding tests and an explicit owner approval in the PR.
2. **No direct bank access.** Bank Hapoalim data arrives only as files the owner uploads.
   Card scrapers (Isracard/Amex, Max, Cal) use password-only login; if a site asks for an OTP the run is
   skipped — never automate OTP entry or read it from SMS.
3. **Every change goes through a PR** from a `claude/*` branch. Never push to `main`, never force-push `main`.
   The owner approves every diff, including `.md` files.
4. **No secrets in git.** Secrets live only in `deploy/.env` on the server. Never read `.env*` files.
5. **Health data** is encrypted at column level, shown only behind the second dashboard unlock, and never
   included in WhatsApp/email text (only "יש לך תזכורת בריאות אחת").
6. **Logs never contain message bodies, card numbers, ID numbers or health details.**
7. **Don't touch agent-screener**: no shared ports (ours: 8510 dashboard, 8511 API), networks, volumes or units.

## Stack
| Part | Tech |
|---|---|
| Backend | Python 3.12, FastAPI, SQLAlchemy 2 (async) + Alembic, Pydantic v2, `uv` |
| Worker | `arq` (Redis 7) — background jobs + cron schedules |
| DB | PostgreSQL 16 + pgvector |
| AI | `anthropic` Python SDK. `claude-haiku-5-5` for classification/scoring, `claude-sonnet-5-5` for insights/summaries/brief. Budget ≈ $20/month — see `docs/AGENTS.md` |
| Dashboard | Next.js 15 (App Router) + TypeScript + Tailwind v4 (+ shadcn/ui, Recharts). **Hebrew, RTL** |
| Scraper | Node.js 22 + `israeli-bank-scrapers` (internal-only HTTP service) |
| Runtime | Docker Compose (`deploy/docker-compose.yml`) started by systemd (`deploy/systemd/family-hub.service`) |
| Access | Tailscale only; WhatsApp webhook path is the single public endpoint (Tailscale Funnel); dashboard login by passkey |

## Layout
```
backend/   app/{api,agents,ingest,security,notify,models,jobs}, tests/, alembic/   → see backend/CLAUDE.md
dashboard/ Next.js app                                                         → see dashboard/CLAUDE.md
scraper/   card-site scraper service                                           → see scraper/CLAUDE.md
deploy/    docker-compose.yml, .env.example, systemd unit, deploy.sh, backup.sh
docs/      architecture, security, data model, agents, integrations, deployment, workflow, roadmap
```

## Commands
```bash
# backend
cd backend && uv sync && uv run pytest && uv run ruff check . && uv run ruff format --check .
# dashboard
cd dashboard && pnpm install && pnpm lint && pnpm build
# scraper
cd scraper && npm ci && npm test
# whole stack (from repo root)
docker compose -f deploy/docker-compose.yml --env-file deploy/.env up -d --build
```

## Conventions
- User-facing text (dashboard, WhatsApp, email, AI outputs) is **Hebrew**. Code, identifiers, commits and docs are English.
- Money is stored as integer agorot (`amount_agorot`) + ISO currency; dates in UTC, displayed in `Asia/Jerusalem`.
- Every table has `user_id` (multi-user ready: the owner's wife will be added later).
- Every agent run is recorded in `agent_runs` with token usage and cost.
- New agent → follow `.claude/skills/new-agent/SKILL.md`. New bank/card file format → `.claude/skills/new-parser/SKILL.md`.
- Tests use anonymized fixtures only — never commit real transactions, messages or documents.
- Keep PRs to one phase/feature; fill in `.github/pull_request_template.md`.

## Agent skills

### Issue tracker

GitHub Issues in `AviFerman/family-hub`, through the `gh` CLI. The repo is public, so issues are public too. See `docs/agents/issue-tracker.md`.

### Triage labels

The five default labels: `needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`. See `docs/agents/triage-labels.md`.

### Domain docs

Single-context: one `GLOSSARY.md` and `docs/adr/` at the repo root. See `docs/agents/domain.md`.
