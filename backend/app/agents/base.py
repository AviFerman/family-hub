"""BaseAgent: the only place agents call Claude.

Responsibilities: model choice, prompt caching of the (stable) system prompt, stop-reason handling and
cost accounting. Agents subclass it and call ``self.call(...)``; they never use the SDK directly.
Agents receive only data that already passed the OTP filter (docs/SECURITY.md).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, ClassVar

import anthropic

from app.config import MODEL_PRICES_USD, get_settings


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


class BaseAgent:
    name: ClassVar[str] = "base"
    system_prompt: ClassVar[str] = ""
    smart: ClassVar[bool] = False  # False → Haiku (model_fast), True → Sonnet (model_smart)

    def __init__(self, client: anthropic.AsyncAnthropic | None = None) -> None:
        settings = get_settings()
        self.model = settings.model_smart if self.smart else settings.model_fast
        key = settings.anthropic_api_key.get_secret_value() if settings.anthropic_api_key else None
        self.client = client or anthropic.AsyncAnthropic(api_key=key)

    async def call(self, user_content: str | list[dict[str, Any]], max_tokens: int = 4000) -> CallResult:
        started = datetime.now(UTC)
        response = await self.client.messages.create(
            model=self.model,
            max_tokens=max_tokens,
            system=[{"type": "text", "text": self.system_prompt, "cache_control": {"type": "ephemeral"}}],
            messages=[{"role": "user", "content": user_content}],
        )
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
        return CallResult(text, usage, self.model, started, datetime.now(UTC))
