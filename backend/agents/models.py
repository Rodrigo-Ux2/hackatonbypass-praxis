"""Single call point to Claude: structured output, refusals, server fallback and cost."""

import os
import re
from dataclasses import dataclass
from collections.abc import Callable
from typing import Any, Generic, Protocol, TypeVar

import anthropic
import pydantic

from agents.errors import AgentFailure

REASON_MODEL = "claude-sonnet-5-5"
FAST_MODEL = "claude-haiku-4-5"
REPORT_MODEL = "claude-opus-5-5"  # natural-language reports for the manager
CHAT_MODEL = REPORT_MODEL  # conversational assistant with read-only tools
# USD per million tokens (input, output), public API rates.
PRICES = {REASON_MODEL: (2.0, 10.0), FAST_MODEL: (1.0, 5.0), REPORT_MODEL: (4.0, 20.0)}
# Server fallback on safety refusals (Sonnet 5.5 and Opus 5.5); on Sonnet 5.5 only the "default" form is accepted.
BACKING: dict[str, Any] = {"betas": ["server-side-fallback-2026-07-01"], "fallbacks": "default"}

T = TypeVar("T", bound=pydantic.BaseModel)


@dataclass(frozen=True)
class Response(Generic[T]):
    data: T
    model: str
    input_tokens: int
    output_tokens: int
    cost_usd: float


class ClaudeClient(Protocol):
    def structured(self, *, model: str, system: str, messages: list[dict[str, Any]],
                     schema: type[T], max_tokens: int = 16000) -> Response[T]: ...


def anthropic_client(**options: Any) -> anthropic.Anthropic:
    """SDK client. An organization key (sk-ant-usr-…) requires choosing a workspace on every request:
    ANTHROPIC_WORKSPACE_ID sends it as a header. The SDK only reads it in other authentication modes."""
    workspace = os.environ.get('ANTHROPIC_WORKSPACE_ID')
    return anthropic.Anthropic(default_headers={'anthropic-workspace-id': workspace} if workspace else None, **options)


def cost(model: str, input: int, output: int) -> float:
    input_price, output_price = PRICES.get(model, PRICES[REASON_MODEL])
    return round((input * input_price + output * output_price) / 1_000_000, 6)


class ClaudeAnthropic:
    def __init__(self, customer: Any = None, record_use: Callable[[dict], None] | None = None) -> None:
        # max_retries retries connection errors, 408, 409, 429 and 5xx with exponential backoff.
        self._customer = customer or anthropic_client(max_retries=2, timeout=120.0)
        self._record_use = record_use

    def with_record(self, record_use: Callable[[dict], None]) -> 'ClaudeAnthropic':
        return ClaudeAnthropic(customer=self._customer, record_use=record_use)

    def with_limits(self, *, timeout: float) -> 'ClaudeAnthropic':
        # The graph owns retries and charges every attempt to its durable budget.
        return ClaudeAnthropic(customer=self._customer.with_options(timeout=timeout, max_retries=0),
                               record_use=self._record_use)

    def structured(self, *, model: str, system: str, messages: list[dict[str, Any]],
                     schema: type[T], max_tokens: int = 16000) -> Response[T]:
        extra = BACKING if model in (REASON_MODEL, REPORT_MODEL) else {}
        try:
            response = self._customer.beta.messages.parse(
                model=model, max_tokens=max_tokens, system=system, messages=messages,
                output_format=schema, **extra)
        except pydantic.ValidationError as error:
            raise AgentFailure("invalid_response",
                              f"La respuesta no cumple el esquema ({error.error_count()} errores)") from error
        except anthropic.APIConnectionError as error:  # includes APITimeoutError
            raise AgentFailure("model_unavailable", "No hubo conexión con la API de Claude", retryable=True) from error
        except anthropic.APIStatusError as error:
            raise AgentFailure("model_unavailable", f"La API de Claude respondió {error.status_code}",
                               retryable=error.status_code in (408, 409, 429) or error.status_code >= 500) from error

        self._record(response)
        if response.stop_reason == "refusal":
            category = response.stop_details.category if response.stop_details else None
            raise AgentFailure("model_rejection", f"El modelo declinó la solicitud (categoría: {category})")
        if response.stop_reason == "max_tokens" or response.parsed_output is None:
            raise AgentFailure("invalid_response", f"Respuesta incompleta (stop_reason={response.stop_reason})")
        use = response.usage
        return Response(data=response.parsed_output, model=response.model,
                         input_tokens=use.input_tokens, output_tokens=use.output_tokens,
                         cost_usd=cost(response.model, use.input_tokens, use.output_tokens))

    def with_tools(self, *, model: str, system: str, messages: list[dict[str, Any]],
                         tools: list[dict[str, Any]], use_tools: bool = True,
                         effort: str = "medium", max_tokens: int = 16000) -> Any:
        """One turn with client tools; the caller runs the tool_use blocks and repeats. Returns the SDK
        message as is: its `content` is resent unchanged in the next turn (reasoning and fallback
        blocks included). `use_tools=False` asks for the final answer without further calls."""
        extra = BACKING if model in (REASON_MODEL, REPORT_MODEL) else {}
        try:
            response = self._customer.beta.messages.create(
                model=model, max_tokens=max_tokens, system=system, messages=messages, tools=tools,
                tool_choice={"type": "auto" if use_tools else "none"},
                output_config={"effort": effort}, cache_control={"type": "ephemeral"}, **extra)
        except anthropic.APIConnectionError as error:
            raise AgentFailure("model_unavailable", "No hubo conexión con la API de Claude") from error
        except anthropic.APIStatusError as error:
            raise AgentFailure("model_unavailable", f"La API de Claude respondió {error.status_code}") from error
        self._record(response, cache_own=True)
        if response.stop_reason == "refusal":
            category = response.stop_details.category if response.stop_details else None
            raise AgentFailure("model_rejection", f"El modelo declinó la solicitud (categoría: {category})")
        if response.stop_reason == "max_tokens":
            raise AgentFailure("invalid_response", "La respuesta quedó incompleta (max_tokens)")
        return response

    def _record(self, response: Any, cache_own: bool = False) -> None:
        """Without a known rate the cost stays None. The cache is only priced if this call requested it
        (5-minute ephemeral: writing costs 1.25 times the input and reading, 0.1 times)."""
        if not self._record_use:
            return
        use = response.usage
        written = getattr(use, 'cache_creation_input_tokens', 0) or 0
        read = getattr(use, 'cache_read_input_tokens', 0) or 0
        # The API returns the id with a date (claude-haiku-4-5-20251001); the rate is the alias's.
        price = PRICES.get(re.sub(r'-\d{8}$', '', response.model))
        known = price and (cache_own or not (written or read))
        self._record_use({'supplier': 'claude', 'model': response.model,
            'input_tokens': use.input_tokens + written + read, 'output_tokens': use.output_tokens,
            'cost_usd': round((use.input_tokens * price[0] + written * price[0] * 1.25 + read * price[0] * 0.1
                                + use.output_tokens * price[1]) / 1_000_000, 6) if known else None})
