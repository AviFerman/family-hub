"""Runtime settings, read from environment variables (deploy/.env on the server)."""

from functools import lru_cache

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=None, extra="ignore")

    app_env: str = "dev"
    timezone: str = "Asia/Jerusalem"

    # Finance (card sync, uploads, anomaly alerts, saving tips). Paused since 2026-12: the card sites block
    # automated logins, so off by default. On = finance pages, APIs and jobs; also start the scraper with
    # COMPOSE_PROFILES=finance (see deploy/.env.example).
    finance_enabled: bool = False

    database_url: str = "postgresql+asyncpg://familyhub:familyhub@postgres:5432/familyhub"
    redis_url: str = "redis://redis:6379/0"

    anthropic_api_key: SecretStr | None = None
    model_fast: str = "claude-haiku-5-5"
    model_smart: str = "claude-sonnet-5-5"
    ai_monthly_budget_usd: float = 20.0

    master_key: SecretStr | None = None
    health_key: SecretStr | None = None

    otp_blocked_senders: list[str] = Field(default_factory=list)

    # Passkey login. RP ID = the host name the dashboard is opened on (e.g. aviserver.<tailnet>.ts.net,
    # served over HTTPS by `tailscale serve`); origin = the full URL. SETUP_TOKEN gates the one-time
    # owner registration.
    webauthn_rp_id: str = "localhost"
    webauthn_rp_name: str = "Family Hub"
    webauthn_origin: str = "http://localhost:8510"
    setup_token: SecretStr | None = None
    session_days: int = 30

    # Uploaded bank / card files wait here (outside any web root) until the worker parses and deletes them.
    upload_dir: str = "/data/uploads"
    upload_max_bytes: int = 10 * 1024 * 1024

    scraper_url: str = "http://scraper:3100"

    # WhatsApp Cloud API (Meta). Alerts use pre-approved templates — see docs/INTEGRATIONS.md.
    whatsapp_token: SecretStr | None = None
    whatsapp_phone_number_id: str | None = None
    whatsapp_app_secret: SecretStr | None = None
    whatsapp_verify_token: SecretStr | None = None
    whatsapp_api_version: str = "v23.0"
    whatsapp_template_lang: str = "he"

    @property
    def cookie_secure(self) -> bool:
        return self.webauthn_origin.startswith("https://")


# USD per 1M tokens: (input, output, cache_read, cache_write_5m). Keep in sync with docs/AGENTS.md.
MODEL_PRICES_USD: dict[str, tuple[float, float, float, float]] = {
    "claude-haiku-5-5": (0.10, 0.50, 0.01, 0.125),
    "claude-sonnet-5-5": (2.00, 10.00, 0.10, 2.50),
}


@lru_cache
def get_settings() -> Settings:
    return Settings()
