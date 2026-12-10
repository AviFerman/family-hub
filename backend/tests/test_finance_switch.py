"""Finance is off by default (FINANCE_ENABLED=false): its APIs answer 404 and its jobs are not scheduled."""

from app.jobs.worker import jobs

FINANCE_JOBS = {"process_upload", "card_sync", "card_sync_one", "finance_insights"}


async def test_finance_endpoints_are_off(logged_in) -> None:
    for path in ["/api/finance/summary", "/api/finance/transactions", "/api/uploads"]:
        assert (await logged_in.get(path)).status_code == 404
    creds = {"credentials": {"username": "u", "password": "p"}}
    assert (await logged_in.put("/api/settings/cards/max", json=creds)).status_code == 404
    assert (await logged_in.post("/api/settings/cards/max/sync")).status_code == 404
    assert (await logged_in.delete("/api/settings/cards/max")).status_code == 404


async def test_settings_hide_cards(logged_in) -> None:
    s = (await logged_in.get("/api/settings")).json()
    assert s["finance_enabled"] is False
    assert s["cards"] == [] and s["supported_companies"] == []
    assert s["quiet_start"] == "22:00"  # the rest of the settings page still works


async def test_overview(logged_in) -> None:
    r = await logged_in.get("/api/overview")
    assert r.status_code == 200
    assert r.json() == {"finance_enabled": False, "ai_cost_month_usd": 0.0, "ai_budget_usd": 20.0}


async def test_overview_requires_login(api) -> None:
    assert (await api.get("/api/overview")).status_code == 401


async def test_overview_follows_the_switch(logged_in, finance_on) -> None:
    assert (await logged_in.get("/api/overview")).json()["finance_enabled"] is True


def test_worker_skips_finance_jobs_when_off() -> None:
    functions, crons = jobs(finance=False)
    assert not FINANCE_JOBS & {f.__name__ for f in functions}
    assert {c.name for c in crons} == {"cron:heartbeat", "cron:send_outbox_job"}


def test_worker_schedules_finance_jobs_when_on() -> None:
    functions, crons = jobs(finance=True)
    assert {f.__name__ for f in functions} >= FINANCE_JOBS
    assert {c.name for c in crons} >= {"cron:card_sync", "cron:finance_insights"}
