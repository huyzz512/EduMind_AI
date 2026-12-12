"""Task-specific OpenAI profiles and conservative preflight token budgets."""

import json
import math
import time
from collections.abc import Callable, Mapping
from typing import Annotated, Literal, Protocol

from pydantic import Field, SecretStr, model_validator

from edumind_ai_core.config import DEFAULT_OPENAI_MODEL
from edumind_ai_core.contracts.base import ContractModel, NonEmptyStr
from edumind_ai_core.contracts.errors import fail
from edumind_ai_core.providers.base import LLMRequest, LLMResponse, ProviderMetadata
from edumind_ai_core.providers.openai import (
    HTTPTransport,
    OpenAIProvider,
    OpenAIProviderConfig,
    ReasoningEffort,
    urllib_transport,
)
from edumind_ai_core.providers.telemetry import ProviderCallEvent, emit_provider_call

TaskName = Literal["qa", "extraction", "summary", "flashcard", "mindmap", "mcq", "critic", "revision"]


class ModelProfile(ContractModel):
    task: TaskName
    model: NonEmptyStr
    reasoning_effort: ReasoningEffort
    context_tokens: Annotated[int, Field(strict=True, ge=128, le=1000000)]
    context_window_tokens: Annotated[int, Field(strict=True, ge=128, le=1050000)] = 1050000
    max_output_tokens: Annotated[int, Field(strict=True, ge=128, le=128000)]
    timeout_seconds: Annotated[float, Field(gt=0, le=300, allow_inf_nan=False)] = 30.0
    max_retries: Annotated[int, Field(strict=True, ge=0, le=2)] = 0
    prompt_version: NonEmptyStr = "v3-openai-1"

    @model_validator(mode="after")
    def retries(self) -> "ModelProfile":
        if self.task == "qa" and self.max_retries > 1:
            raise ValueError("Interactive QA allows at most one provider retry")
        if self.context_tokens > self.context_window_tokens or self.max_output_tokens >= self.context_window_tokens:
            raise ValueError("Prompt and output budgets must fit the model context window")
        return self


def default_profiles(
    *,
    generation_model: str = DEFAULT_OPENAI_MODEL,
    extraction_model: str = DEFAULT_OPENAI_MODEL,
    review_model: str = DEFAULT_OPENAI_MODEL,
) -> dict[TaskName, ModelProfile]:
    """Quality-first OpenAI routing for the production learning pipeline."""
    rows = {
        "qa": (generation_model, "medium", 6000, 2048, 1),
        "extraction": (extraction_model, "low", 8000, 4096, 0),
        "summary": (generation_model, "medium", 12000, 6144, 0),
        "flashcard": (generation_model, "medium", 8000, 6144, 0),
        "mindmap": (generation_model, "medium", 10000, 6144, 0),
        "mcq": (generation_model, "medium", 12000, 8192, 0),
        "critic": (review_model, "medium", 8000, 4096, 0),
        "revision": (review_model, "medium", 8000, 4096, 0),
    }
    return {
        task: ModelProfile(
            task=task, model=model, reasoning_effort=effort,
            context_tokens=context, max_output_tokens=output,
            context_window_tokens=128000 if model.startswith("gpt-4o") else 1050000,
            max_retries=retries, prompt_version=f"v3-{task}-openai-1",
        )
        for task, (model, effort, context, output, retries) in rows.items()
    }


class TokenCounter(Protocol):
    model: str

    def count(self, text: str) -> int: ...


class OpenAITokenCounter:
    """Conservative local preflight estimate; authoritative usage comes from Responses."""

    def __init__(self, *, model: str):
        self.model = model
        self._cache: dict[str, int] = {}

    def count(self, text: str) -> int:
        if text in self._cache:
            return self._cache[text]
        # UTF-8 bytes / 3 is conservative for mixed Vietnamese/English JSON;
        # add 15% for message framing and tokenizer variance.
        value = max(1, math.ceil((len(text.encode("utf-8")) / 3) * 1.15))
        self._cache[text] = value
        return value

    def count_request(self, request: LLMRequest) -> int:
        material = json.dumps({
            "instructions": request.system_instruction,
            "input": request.user_data,
            "schema": request.response_schema,
        }, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        started = time.monotonic()
        counted = self.count(material)
        emit_provider_call(ProviderCallEvent(
            operation="count_tokens", task=request.task, model=self.model,
            prompt_version=request.prompt_version,
            latency_ms=max(0.0, (time.monotonic() - started) * 1000),
            status="succeeded", counted_tokens=counted,
        ))
        return counted


class TaskProvider:
    """One OpenAI profile per task; background workers own whole-job retries."""

    def __init__(
        self,
        *,
        api_key: SecretStr,
        profiles: Mapping[TaskName, ModelProfile] | None = None,
        transport: HTTPTransport = urllib_transport,
        sleeper: Callable[[float], None] | None = None,
        base_url: str = "https://api.openai.com/v1",
    ):
        self.api_key = api_key
        self.profiles = dict(profiles or default_profiles())
        self.transport = transport
        self.sleeper = sleeper
        self.base_url = base_url
        self.runs: list[ProviderMetadata] = []

    def generate(self, task: TaskName, request: LLMRequest) -> LLMResponse:
        profile = self.profiles[task]
        config = OpenAIProviderConfig(
            api_key=self.api_key, model=profile.model,
            reasoning_effort=profile.reasoning_effort,
            timeout_seconds=profile.timeout_seconds,
            max_retries=profile.max_retries,
            max_output_tokens=profile.max_output_tokens,
            base_url=self.base_url,
            store=False,
        )
        kwargs = {"transport": self.transport}
        if self.sleeper is not None:
            kwargs["sleeper"] = self.sleeper
        response = OpenAIProvider(config, **kwargs).generate(request)
        self.runs.append(response.metadata)
        return response

    def counter(self, task: TaskName) -> OpenAITokenCounter:
        return OpenAITokenCounter(model=self.profiles[task].model)


def check_request_budget(request: LLMRequest, profile: ModelProfile, counter: TokenCounter) -> int:
    if counter.model != profile.model:
        raise ValueError("Token counter model does not match generation model")
    if hasattr(counter, "count_request"):
        counted = counter.count_request(request)
    else:
        material = json.dumps({
            "instructions": request.system_instruction,
            "input": request.user_data,
            "schema": request.response_schema,
        }, ensure_ascii=False, sort_keys=True)
        counted = counter.count(material)
    if counted > profile.context_tokens or counted + profile.max_output_tokens > profile.context_window_tokens:
        raise fail("context_budget_exceeded", "Request exceeds model context budget", "provider_config")
    return counted
