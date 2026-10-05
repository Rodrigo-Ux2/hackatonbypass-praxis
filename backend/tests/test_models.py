from types import SimpleNamespace

import anthropic
import httpx2
import pydantic
import pytest

from agents.errors import AgentFailure
from agents.models import FAST_MODEL, REASON_MODEL, ClaudeAnthropic


class Schema(pydantic.BaseModel):
    text: str


class _Messages:
    def __init__(self, result):
        self.result, self.kwargs = result, None

    def parse(self, **kwargs):
        self.kwargs = kwargs
        if isinstance(self.result, Exception):
            raise self.result
        return self.result


def _claude(result):
    messages = _Messages(result)
    return ClaudeAnthropic(customer=SimpleNamespace(beta=SimpleNamespace(messages=messages))), messages


def _response(stop="end_turn", parsed=Schema(text="ok"), details=None, model=REASON_MODEL):
    return SimpleNamespace(stop_reason=stop, stop_details=details, parsed_output=parsed, model=model,
                           usage=SimpleNamespace(input_tokens=1000, output_tokens=500))


def _call(claude, model=REASON_MODEL):
    return claude.structured(model=model, system="s", messages=[{"role": "user", "content": "x"}], schema=Schema)


def test_valid_response_carries_data_and_cost():
    claude, _ = _claude(_response())
    r = _call(claude)
    assert r.data == Schema(text="ok") and r.input_tokens == 1000
    assert r.cost_usd == pytest.approx((1000 * 2 + 500 * 10) / 1_000_000)


def test_sonnet_carries_fallback_and_haiku_does_not():
    claude, messages = _claude(_response())
    _call(claude)
    assert messages.kwargs["fallbacks"] == "default"
    assert messages.kwargs["betas"] == ["server-side-fallback-2026-07-01"]
    claude, messages = _claude(_response(model=FAST_MODEL))
    _call(claude, FAST_MODEL)
    assert "fallbacks" not in messages.kwargs and messages.kwargs["output_format"] is Schema


def test_model_rejection():
    claude, _ = _claude(_response(stop="refusal", parsed=None, details=SimpleNamespace(category="cyber")))
    with pytest.raises(AgentFailure) as failure:
        _call(claude)
    assert failure.value.code == "model_rejection" and "cyber" in failure.value.message


def test_truncated_response_is_invalid():
    claude, _ = _claude(_response(stop="max_tokens", parsed=None))
    with pytest.raises(AgentFailure) as failure:
        _call(claude)
    assert failure.value.code == "invalid_response"


def test_violated_schema_is_invalid_response():
    try:
        Schema.model_validate({})
    except pydantic.ValidationError as error:
        validation = error
    claude, _ = _claude(validation)
    with pytest.raises(AgentFailure) as failure:
        _call(claude)
    assert failure.value.code == "invalid_response"


def test_without_connection_model_is_unavailable():
    error = anthropic.APIConnectionError(request=httpx2.Request("POST", "https://api.anthropic.com/v1/messages"))
    claude, _ = _claude(error)
    with pytest.raises(AgentFailure) as failure:
        _call(claude)
    assert failure.value.code == "model_unavailable"
