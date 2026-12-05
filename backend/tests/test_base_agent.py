from types import SimpleNamespace

import pytest

from app.agents.base import AgentRefusedError, BaseAgent, Usage


class FakeMessages:
    def __init__(self, stop_reason: str = "end_turn") -> None:
        self.stop_reason = stop_reason
        self.kwargs: dict = {}

    async def create(self, **kwargs):
        self.kwargs = kwargs
        text = '{"ok": true}' if "format" in kwargs.get("output_config", {}) else "שלום"
        return SimpleNamespace(
            stop_reason=self.stop_reason,
            content=[SimpleNamespace(type="text", text=text)],
            usage=SimpleNamespace(
                input_tokens=1000,
                output_tokens=200,
                cache_read_input_tokens=5000,
                cache_creation_input_tokens=0,
            ),
        )


class EchoAgent(BaseAgent):
    name = "echo"
    system_prompt = "ענה בעברית."


async def test_call_returns_text_and_cost() -> None:
    fake = FakeMessages()
    agent = EchoAgent(client=SimpleNamespace(messages=fake))
    result = await agent.call("hi")
    assert result.text == "שלום"
    assert fake.kwargs["model"] == "claude-haiku-5-5"
    assert fake.kwargs["system"][0]["cache_control"] == {"type": "ephemeral"}
    # 1000*0.10 + 200*0.50 + 5000*0.01 = 250 → $0.00025
    assert result.usage.cost_usd(result.model) == pytest.approx(0.00025)


async def test_refusal_raises() -> None:
    agent = EchoAgent(client=SimpleNamespace(messages=FakeMessages("refusal")))
    with pytest.raises(AgentRefusedError):
        await agent.call("hi")


def test_unknown_model_costs_zero() -> None:
    assert Usage(10, 10).cost_usd("unknown") == 0


class SmartAgent(BaseAgent):
    name = "smart"
    smart = True
    effort = "medium"


async def test_structured_output_and_effort() -> None:
    fake = FakeMessages()
    agent = EchoAgent(client=SimpleNamespace(messages=fake))
    result = await agent.call("hi", schema={"type": "object"})
    assert result.data == {"ok": True}
    assert fake.kwargs["output_config"] == {
        "effort": "low",
        "format": {"type": "json_schema", "schema": {"type": "object"}},
    }


async def test_smart_agent_uses_sonnet_with_fallback() -> None:
    fake = FakeMessages()
    agent = SmartAgent(client=SimpleNamespace(beta=SimpleNamespace(messages=fake)))
    await agent.call("hi")
    assert fake.kwargs["model"] == "claude-sonnet-5-5"
    assert fake.kwargs["fallbacks"] == "default" and fake.kwargs["betas"] == [
        "server-side-fallback-2026-07-01"
    ]
    assert fake.kwargs["output_config"] == {"effort": "medium"}
