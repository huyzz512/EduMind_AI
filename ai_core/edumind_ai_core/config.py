"""Explicit environment loading, without global state or system modifications."""

import os
from collections.abc import Mapping
from typing import Annotated

from pydantic import Field, StrictBool, model_validator

from edumind_ai_core.contracts.base import (
    ContractModel,
    NonEmptyStr,
    NonNegativeInt,
    PositiveInt,
)


DEFAULT_GEMINI_MODEL = "gemini-3.5-flash-lite"


class AIConfig(ContractModel):
    """Initial processing policy; defaults are proposals, not tuned parameters."""

    pipeline_version: NonEmptyStr = "0.1.0"
    max_document_bytes: PositiveInt = 50 * 1024 * 1024
    max_pages: PositiveInt = 500
    ocr_enabled: StrictBool = False
    chunk_size_tokens: PositiveInt = 512
    chunk_overlap_tokens: NonNegativeInt = 64
    llm_model: NonEmptyStr = DEFAULT_GEMINI_MODEL
    llm_timeout_seconds: Annotated[float, Field(strict=True, gt=0, allow_inf_nan=False)] = 30.0
    llm_max_retries: Annotated[int, Field(strict=True, ge=0, le=5)] = 2
    embedding_model: NonEmptyStr = "BAAI/bge-m3"
    embedding_batch_size: PositiveInt = 8

    @model_validator(mode="after")
    def validate_chunk_budget(self) -> "AIConfig":
        if self.chunk_overlap_tokens >= self.chunk_size_tokens:
            raise ValueError("chunk_overlap_tokens must be less than chunk_size_tokens")
        return self

    @classmethod
    def from_env(cls, environ: Mapping[str, str] | None = None) -> "AIConfig":
        """Load only EDUMIND_AI_ variables; errors identify a key, not its value.

        No .env file is read automatically. Unknown prefixed keys are rejected to
        catch mistakes. Credentials belong to a future provider-specific config.
        """
        source = os.environ if environ is None else environ
        prefix = "EDUMIND_AI_"
        names = {name.upper(): name for name in cls.model_fields}
        values: dict[str, object] = {}
        integer_fields = {
            "max_document_bytes", "max_pages", "chunk_size_tokens",
            "chunk_overlap_tokens", "llm_max_retries", "embedding_batch_size",
        }
        for key, value in source.items():
            if not key.startswith(prefix):
                continue
            field = names.get(key[len(prefix):])
            if field is None:
                raise ValueError(f"Unknown AI configuration key: {key}")
            try:
                if field in integer_fields:
                    if not value.strip() or not value.strip().lstrip("+-").isdigit():
                        raise ValueError
                    values[field] = int(value)
                elif field == "ocr_enabled":
                    normalized = value.strip().lower()
                    if normalized not in {"true", "false", "1", "0"}:
                        raise ValueError
                    values[field] = normalized in {"true", "1"}
                elif field == "llm_timeout_seconds":
                    values[field] = float(value)
                else:
                    values[field] = value
            except ValueError:
                raise ValueError(f"Invalid AI configuration key: {key}") from None
        return cls.model_validate(values)
