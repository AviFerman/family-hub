---
name: new-agent
description: Recipe for adding a new Family Hub agent (backend/app/agents) — base class, tools, schedule, cost tracking, tests and docs. Use whenever a new agent or scheduled AI job is added.
---

# Adding an agent

1. **Read first**: `docs/AGENTS.md` (model choice + budget), `docs/SECURITY.md` (OTP + health rules).
2. **Create** `backend/app/agents/<name>.py` with a class extending `BaseAgent` (`backend/app/agents/base.py`):
   - `name = "<name>"`, `model = settings.model_fast` (Haiku) unless the job needs reasoning/writing → `settings.model_smart` (Sonnet).
   - System prompt as a module-level constant (stable text → prompt caching works). Hebrew output instructions included.
   - Output: a Pydantic model; never parse free text.
   - Inputs that came from SMS/email/scraper must already have passed `otp_filter` — assert it, don't re-fetch raw data.
3. **Rules before AI**: if a deterministic rule/SQL can answer, do that and call Claude only for the remainder.
4. **Schedule**: register the job function in `backend/app/jobs/worker.py` (`functions` and, if periodic, `cron_jobs`).
   Times are `Asia/Jerusalem`.
5. **Notifications** go through `backend/app/notify/` only. Health-related text must use the generic template.
6. **Cost**: `BaseAgent.call()` records every request in `agent_runs`; don't call the SDK directly.
7. **Tests** in `backend/tests/agents/test_<name>.py`: mock the Anthropic client; test the rules path and
   the output schema. Use anonymized fixtures in `backend/tests/fixtures/`.
8. **Docs**: add a row to the agents table in `docs/AGENTS.md`; update `docs/DATA_MODEL.md` if tables changed
   (plus an Alembic migration).
9. **Dashboard**: if it produces user-visible output, add/extend a page (Hebrew, RTL).
10. Open a PR; list the expected monthly cost impact in the PR description.
