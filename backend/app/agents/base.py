"""BaseAgent: the only place agents call Claude.

Responsibilities: model choice, prompt caching of the (stable) system prompt, stop-reason handling and
cost accounting. Agents subclass it and call ``self.call(...)``; they never use the SDK directly.
Agents receive only data that already passed the OTP filter (docs/SECURITY.md).
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, ClassVar

import anthropic
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import MODEL_PRICES_USD, get_settings
from app.models import AgentRun

# Server-side refusal fallback (Sonnet path): a declined request is re-run on a fallback model in the
# same call instead of failing. Haiku has no server-side fallback; a refusal there raises.
FALLBACK_BETA = "server-side-fallback-2026-07-01"


class AgentRefusedError(RuntimeError):
    """Claude declined the request (stop_reason == "refusal")."""


@dataclass
class Usage:
    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_tokens: int = 0
    cache_write_tokens: int = 0

    def cost_usd(self, model: str) -> float:
        p_in, p_out, p_cache_read, p_cache_write = MODEL_PRICES_USD.get(model, (0.0, 0.0, 0.0, 0.0))
        return (
            self.input_tokens * p_in
            + self.output_tokens * p_out
            + self.cache_read_tokens * p_cache_read
            + self.cache_write_tokens * p_cache_write
        ) / 1_000_000


@dataclass
class CallResult:
    text: str
    usage: Usage
    model: str
    started_at: datetime
    finished_at: datetime
    data: Any = None


class BudgetExceededError(RuntimeError):
    """Month-to-date AI spend reached AI_MONTHLY_BUDGET_USD; non-essential agents stop."""


class BaseAgent:
    name: ClassVar[str] = "base"
    system_prompt: ClassVar[str] = ""
    smart: ClassVar[bool] = False  # False → Haiku (model_fast), True → Sonnet (model_smart)
    effort: ClassVar[str] = "low"  # low for classification; agents that write set medium
    essential: ClassVar[bool] = False  # essential agents (anomaly alerts, daily brief) ignore the budget cap

    def __init__(self, client: anthropic.AsyncAnthropic | None = None) -> None:
        settings = get_settings()
        self.model = settings.model_smart if self.smart else settings.model_fast
        key = settings.anthropic_api_key.get_secret_value() if settings.anthropic_api_key else None
        self.client = client or anthropic.AsyncAnthropic(api_key=key)

    async def call(
        self,
        user_content: str | list[dict[str, Any]],
        max_tokens: int = 4000,
        schema: dict[str, Any] | None = None,
    ) -> CallResult:
        """One request. With ``schema`` the reply is constrained JSON (``CallResult.data``)."""
        started = datetime.now(UTC)
        output_config: dict[str, Any] = {"effort": self.effort}
        if schema is not None:
            output_config["format"] = {"type": "json_schema", "schema": schema}
        kwargs: dict[str, Any] = {
            "model": self.model,
            "max_tokens": max_tokens,
            "system": [{"type": "text", "text": self.system_prompt, "cache_control": {"type": "ephemeral"}}],
            "messages": [{"role": "user", "content": user_content}],
            "output_config": output_config,
        }
        if self.smart:
            response = await self.client.beta.messages.create(
                **kwargs, betas=[FALLBACK_BETA], fallbacks="default"
            )
        else:
            response = await self.client.messages.create(**kwargs)
        if response.stop_reason == "refusal":
            raise AgentRefusedError(f"{self.name}: request refused")

        u = response.usage
        usage = Usage(
            input_tokens=u.input_tokens,
            output_tokens=u.output_tokens,
            cache_read_tokens=getattr(u, "cache_read_input_tokens", 0) or 0,
            cache_write_tokens=getattr(u, "cache_creation_input_tokens", 0) or 0,
        )
        text = "".join(block.text for block in response.content if block.type == "text")
        data = json.loads(text) if schema is not None else None
        return CallResult(text, usage, self.model, started, datetime.now(UTC), data)

    async def record(
        self,
        db: AsyncSession,
        user_id: int | None,
        result: CallResult | None = None,
        *,
        status: str = "ok",
        error: str | None = None,
    ) -> None:
        """Store tokens and cost — never prompts or responses — in ``agent_runs``."""
        now = datetime.now(UTC)
        u = result.usage if result else Usage()
        db.add(
            AgentRun(
                user_id=user_id,
                agent=self.name,
                model=self.model,
                status=status,
                started_at=result.started_at if result else now,
                finished_at=result.finished_at if result else now,
                input_tokens=u.input_tokens,
                output_tokens=u.output_tokens,
                cache_read_tokens=u.cache_read_tokens,
                cache_write_tokens=u.cache_write_tokens,
                cost_usd=u.cost_usd(self.model),
                error=error,
            )
        )
        await db.flush()

    async def check_budget(self, db: AsyncSession) -> None:
        if self.essential:
            return
        if await month_to_date_cost(db) >= get_settings().ai_monthly_budget_usd:
            raise BudgetExceededError(f"{self.name}: monthly AI budget reached")


async def month_to_date_cost(db: AsyncSession, now: datetime | None = None) -> float:
    now = now or datetime.now(UTC)
    start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    total = await db.scalar(
        select(func.coalesce(func.sum(AgentRun.cost_usd), 0)).where(AgentRun.started_at >= start)
    )
    return float(total)
