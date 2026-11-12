"""Task profiles and model-accurate Gemini token counting for opt-in v2."""

import json
import re
import time
from collections.abc import Callable, Mapping
from typing import Annotated, Literal, Protocol
from urllib.error import URLError

from pydantic import Field, SecretStr, model_validator

from edumind_ai_core.contracts.base import ContractModel, NonEmptyStr
from edumind_ai_core.contracts.errors import AICoreError, fail
from edumind_ai_core.providers.base import LLMRequest, LLMResponse, ProviderMetadata
from edumind_ai_core.providers.telemetry import ProviderCallEvent, emit_provider_call
from edumind_ai_core.providers.gemini import GeminiProvider, GeminiProviderConfig, HTTPTransport, urllib_transport

TaskName = Literal["qa", "extraction", "summary", "flashcard", "mindmap", "mcq", "critic", "revision"]


class ModelProfile(ContractModel):
    task: TaskName
    model: NonEmptyStr
    thinking_level: Literal["minimal", "low", "medium", "high"]
    context_tokens: Annotated[int, Field(strict=True, ge=128, le=1000000)]
    context_window_tokens: Annotated[int, Field(strict=True, ge=128, le=1000000)] = 1000000
    max_output_tokens: Annotated[int, Field(strict=True, ge=128, le=65536)]
    timeout_seconds: Annotated[float, Field(gt=0, le=300, allow_inf_nan=False)] = 30.0
    max_retries: Annotated[int, Field(strict=True, ge=0, le=2)] = 0
    prompt_version: NonEmptyStr = "v2-1"

    @model_validator(mode="after")
    def retries(self) -> "ModelProfile":
        if self.task == "qa" and self.max_retries > 1:
            raise ValueError("Interactive QA allows at most one provider retry")
        if self.context_tokens > self.context_window_tokens or self.max_output_tokens >= self.context_window_tokens:
            raise ValueError("Prompt and output budgets must fit the model context window")
        return self


def default_profiles(*, generation_model: str = "gemini-3.6-flash",
                     extraction_model: str = "gemini-3.5-flash-lite") -> dict[TaskName, ModelProfile]:
    """Starting profiles, not benchmark-certified optimal settings."""
    rows = {
        "qa": (generation_model, "medium", 6000, 2048, 1),
        "extraction": (extraction_model, "low", 8000, 4096, 0),
        "summary": (generation_model, "medium", 12000, 6144, 0),
        "flashcard": (generation_model, "medium", 8000, 6144, 0),
        "mindmap": (generation_model, "medium", 10000, 6144, 0),
        "mcq": (generation_model, "medium", 12000, 8192, 0),
        "critic": (generation_model, "low", 8000, 4096, 0),
        "revision": (generation_model, "medium", 8000, 4096, 0),
    }
    return {task: ModelProfile(task=task, model=model, thinking_level=level,
                               context_tokens=context, max_output_tokens=output,
                               max_retries=retries, prompt_version=f"v2-{task}-1")
            for task, (model, level, context, output, retries) in rows.items()}


class TokenCounter(Protocol):
    model: str

    def count(self, text: str) -> int: ...


class GeminiTokenCounter:
    """Uses models.countTokens. An offline test must inject a labelled test counter."""

    def __init__(self, *, model: str, api_key: SecretStr,
                 transport: HTTPTransport = urllib_transport, timeout_seconds: float = 10.0):
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", model):
            raise ValueError("Invalid model ID")
        if not api_key.get_secret_value():
            raise ValueError("API key required")
        self.model = model
        self._key = api_key
        self._transport = transport
        self.timeout_seconds = timeout_seconds
        self._cache: dict[str, int] = {}

    def count(self, text: str) -> int:
        return self._count({"contents": [{"role": "user", "parts": [{"text": text}]}]})

    def count_request(self, request: LLMRequest) -> int:
        # Count the actual prompt layout, including systemInstruction. Gemini's
        # countTokens does not count output schema or future thinking tokens.
        return self._count({"generateContentRequest": {
            "model": f"models/{self.model}",
            "systemInstruction": {"parts": [{"text": request.system_instruction}]},
            "contents": [{"role": "user", "parts": [{"text": json.dumps(request.user_data, ensure_ascii=False)}]}],
        }})

    def _count(self, payload: dict) -> int:
        key = json.dumps(payload, ensure_ascii=False, sort_keys=True)
        if key in self._cache:
            return self._cache[key]
        body = key.encode("utf-8")
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:countTokens"
        started = time.monotonic()
        def record(error_code=None, response=None, counted=None):
            emit_provider_call(ProviderCallEvent(operation="count_tokens", task="token_count",
                model=self.model, latency_ms=max(0.0, (time.monotonic() - started) * 1000),
                status="failed" if error_code else "succeeded", error_code=error_code,
                http_status=response.status if response else None, counted_tokens=counted))
        try:
            response = self._transport(url, {"Content-Type": "application/json",
                                             "x-goog-api-key": self._key.get_secret_value()},
                                       body, self.timeout_seconds)
        except AICoreError as exc:
            record(exc.error.code)
            raise
        except (TimeoutError, URLError, OSError):
            record("token_count_unavailable")
            raise fail("token_count_unavailable", "Model token counting is unavailable", "provider", retryable=True) from None
        if response.status != 200:
            record("token_count_unavailable", response)
            raise fail("token_count_unavailable", "Model token counting failed", "provider",
                       retryable=response.status in {408, 429, 500, 502, 503, 504})
        try:
            value = json.loads(response.body)["totalTokens"]
            if type(value) is not int or value < 0:
                raise ValueError("Invalid count")
        except (ValueError, KeyError, TypeError):
            record("invalid_token_count", response)
            raise fail("invalid_token_count", "Model returned an invalid token count", "provider") from None
        self._cache[key] = value
        record(response=response, counted=value)
        return value


class TaskProvider:
    """One profile per task; background worker owns retries across whole jobs.

    For background tasks, max_retries defaults to zero to prevent a worker retry
    from multiplying hidden provider attempts. QA permits one inline retry.
    """

    def __init__(self, *, api_key: SecretStr, profiles: Mapping[TaskName, ModelProfile] | None = None,
                 transport: HTTPTransport = urllib_transport,
                 sleeper: Callable[[float], None] | None = None):
        self.api_key = api_key
        self.profiles = dict(profiles or default_profiles())
        self.transport = transport
        self.sleeper = sleeper
        # One entry per actual successful provider response, including rejected drafts.
        self.runs: list[ProviderMetadata] = []

    def generate(self, task: TaskName, request: LLMRequest) -> LLMResponse:
        profile = self.profiles[task]
        config = GeminiProviderConfig(api_key=self.api_key, model=profile.model,
                                      thinking_level=profile.thinking_level,
                                      timeout_seconds=profile.timeout_seconds,
                                      max_retries=profile.max_retries,
                                      max_output_tokens=profile.max_output_tokens)
        kwargs = {"transport": self.transport}
        if self.sleeper is not None:
            kwargs["sleeper"] = self.sleeper
        response = GeminiProvider(config, **kwargs).generate(request)
        self.runs.append(response.metadata)
        return response

    def counter(self, task: TaskName) -> GeminiTokenCounter:
        return GeminiTokenCounter(model=self.profiles[task].model, api_key=self.api_key,
                                  transport=self.transport)


def check_request_budget(request: LLMRequest, profile: ModelProfile, counter: TokenCounter) -> int:
    if counter.model != profile.model:
        raise ValueError("Token counter model does not match generation model")
    if hasattr(counter, "count_request"):
        counted = counter.count_request(request)
    else:
        # Explicitly injected offline test counters cannot count Gemini layout.
        material = json.dumps({"system": request.system_instruction, "data": request.user_data,
                               "schema": request.response_schema}, ensure_ascii=False, sort_keys=True)
        counted = counter.count(material)
    if counted > profile.context_tokens or counted + profile.max_output_tokens > profile.context_window_tokens:
        raise fail("context_budget_exceeded", "Request exceeds model context budget", "provider_config")
    return counted
