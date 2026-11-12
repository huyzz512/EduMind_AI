"""Scoped metadata-only observation of physical provider calls; no prompts or credentials."""
from collections.abc import Callable
from contextlib import contextmanager
from contextvars import ContextVar
import logging
from typing import Annotated, Literal
from uuid import uuid4

from pydantic import Field

from edumind_ai_core.contracts.base import ContractModel, NonNegativeInt


class ProviderCallEvent(ContractModel):
    call_id: str = Field(default_factory=lambda: uuid4().hex)
    operation: Literal["generate", "count_tokens"]
    task: str = Field(min_length=1, max_length=128)
    model: str = Field(min_length=1, max_length=128)
    prompt_version: str | None = Field(default=None, max_length=128)
    attempt: Annotated[int, Field(strict=True, ge=1)] = 1
    latency_ms: Annotated[float, Field(ge=0, allow_inf_nan=False)]
    status: Literal["succeeded", "failed"]
    http_status: int | None = Field(default=None, ge=100, le=599)
    error_code: str | None = Field(default=None, pattern=r"^[a-z][a-z0-9_]{0,95}$")
    input_tokens: NonNegativeInt | None = None
    output_tokens: NonNegativeInt | None = None
    total_tokens: NonNegativeInt | None = None
    cached_input_tokens: NonNegativeInt | None = None
    thinking_tokens: NonNegativeInt | None = None
    counted_tokens: NonNegativeInt | None = None


_observer: ContextVar[Callable[[ProviderCallEvent], None] | None] = ContextVar("provider_call_observer", default=None)


@contextmanager
def observe_provider_calls(observer: Callable[[ProviderCallEvent], None]):
    token = _observer.set(observer)
    try:
        yield
    finally:
        _observer.reset(token)


def emit_provider_call(event: ProviderCallEvent) -> None:
    observer = _observer.get()
    if observer is not None:
        try:
            observer(event)
        except Exception:
            # An unavailable audit sink must not repeat an already charged call.
            logging.getLogger(__name__).warning("provider_usage_recording_failed")


def usage_fields(body: bytes) -> dict:
    """Extract numeric usage from OpenAI Responses or legacy provider payloads."""
    import json
    try:
        data = json.loads(body)
        usage = data.get("usage")
        if isinstance(usage, dict):
            input_details = usage.get("input_tokens_details") or {}
            output_details = usage.get("output_tokens_details") or {}
            values = {
                "input_tokens": usage.get("input_tokens"),
                "output_tokens": usage.get("output_tokens"),
                "total_tokens": usage.get("total_tokens"),
                "cached_input_tokens": input_details.get("cached_tokens"),
                "thinking_tokens": output_details.get("reasoning_tokens"),
            }
            return {name: value for name, value in values.items()
                    if type(value) is int and value >= 0}
        usage = data.get("usageMetadata")
        if not isinstance(usage, dict):
            return {}
        names = {"promptTokenCount": "input_tokens", "candidatesTokenCount": "output_tokens",
                 "totalTokenCount": "total_tokens", "cachedContentTokenCount": "cached_input_tokens",
                 "thoughtsTokenCount": "thinking_tokens"}
        result = {target: usage[source] for source, target in names.items()
                  if type(usage.get(source)) is int and usage[source] >= 0}
        # Omitted cache/thinking counts mean none only when usage is present.
        for name in ("cached_input_tokens", "thinking_tokens"):
            if name not in result and next(k for k, v in names.items() if v == name) not in usage:
                result[name] = 0
        return result
    except (ValueError, TypeError, AttributeError):
        return {}
