"""Runtime settings, read from environment variables (deploy/.env on the server)."""

from functools import lru_cache

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=None, extra="ignore")

    app_env: str = "dev"
    timezone: str = "Asia/Jerusalem"

    database_url: str = "postgresql+asyncpg://familyhub:familyhub@postgres:5432/familyhub"
    redis_url: str = "redis://redis:6379/0"

    anthropic_api_key: SecretStr | None = None
    model_fast: str = "claude-haiku-5-5"
    model_smart: str = "claude-sonnet-5-5"
    ai_monthly_budget_usd: float = 20.0

    master_key: SecretStr | None = None
    health_key: SecretStr | None = None

    otp_blocked_senders: list[str] = Field(default_factory=list)


# USD per 1M tokens: (input, output, cache_read, cache_write_5m). Keep in sync with docs/AGENTS.md.
MODEL_PRICES_USD: dict[str, tuple[float, float, float, float]] = {
    "claude-haiku-5-5": (0.10, 0.50, 0.01, 0.125),
    "claude-sonnet-5-5": (2.00, 10.00, 0.10, 2.50),
}


@lru_cache
def get_settings() -> Settings:
    return Settings()
