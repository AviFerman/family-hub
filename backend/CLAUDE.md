# Backend — conventions

- Python 3.12, `uv` for everything (`uv add <pkg>`, `uv run pytest`). Lint/format: `ruff`.
- Layout: `app/api` (FastAPI routers), `app/agents` (one module per agent, all extend `agents/base.py`),
  `app/ingest` (file parsers + registry), `app/security` (OTP filter, encryption), `app/notify`
  (WhatsApp/email, templates, escalation), `app/models` (SQLAlchemy), `app/jobs/worker.py` (arq functions + cron).
- Async everywhere (SQLAlchemy async + asyncpg, httpx, `anthropic.AsyncAnthropic`).
- Schema changes: edit `app/models`, then `uv run alembic revision --autogenerate -m "<msg>"`, review the
  generated file by hand, keep migrations reversible.
- Claude calls only via `BaseAgent.call()` → cost is tracked; models from settings (`model_fast` = Haiku 5.5,
  `model_smart` = Sonnet 5.5). Update `MODEL_PRICES_USD` in `app/config.py` if prices change.
- Ingress endpoints (SMS webhook, email poller, scraper results) must call `otp_filter.is_otp(...)` **before**
  any logging, DB write, enqueue or AI call. Add a test proving an OTP sample is dropped for every new ingress path.
- Never log message bodies, card numbers, ID numbers or health data.
- Tests: `pytest` + `pytest-asyncio`; mock Anthropic with a fake `messages.create`; fixtures must be anonymized.
- `app/security/*` must keep 100% test coverage (enforced in CI).
