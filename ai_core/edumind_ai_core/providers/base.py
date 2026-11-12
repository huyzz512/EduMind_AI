"""Synchronous provider boundary with structured prompts and observable usage."""

from typing import Annotated, Any, Literal, Protocol

from pydantic import Field

from edumind_ai_core.contracts.base import ContractModel, NonEmptyStr, NonNegativeInt

ExecutionMode = Literal["fixture_test", "real_model"]


class LLMRequest(ContractModel):
    task: NonEmptyStr
    system_instruction: NonEmptyStr
    user_data: dict[str, Any]
    response_schema: dict[str, Any]
    prompt_version: NonEmptyStr


class ProviderMetadata(ContractModel):
    model: NonEmptyStr
    mode: ExecutionMode
    prompt_version: NonEmptyStr
    latency_ms: Annotated[float, Field(ge=0, allow_inf_nan=False)]
    attempts: Annotated[int, Field(strict=True, ge=1)] = 1
    input_tokens: NonNegativeInt | None = None
    output_tokens: NonNegativeInt | None = None
    total_tokens: NonNegativeInt | None = None
    cached_input_tokens: NonNegativeInt | None = None
    reasoning_tokens: NonNegativeInt | None = None
    provider_response_id: str | None = None


class LLMResponse(ContractModel):
    text: str
    metadata: ProviderMetadata


class LLMProvider(Protocol):
    def generate(self, request: LLMRequest) -> LLMResponse: ...
