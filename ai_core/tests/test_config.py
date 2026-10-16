"""Configuration policies are validated without contacting model providers."""

import pytest
from pydantic import ValidationError

from edumind_ai_core.config import AIConfig


def test_environment_overrides_are_explicit_and_unrelated_variables_are_ignored():
    config = AIConfig.from_env({
        "EDUMIND_AI_MAX_PAGES": "12",
        "EDUMIND_AI_CHUNK_SIZE_TOKENS": "100",
        "EDUMIND_AI_CHUNK_OVERLAP_TOKENS": "10",
        "EDUMIND_AI_OCR_ENABLED": "TRUE",
        "EDUMIND_AI_LLM_TIMEOUT_SECONDS": "2.5",
        "EDUMIND_AI_LLM_MODEL": "fixture-model",
        "OTHER_PROVIDER_API_KEY": "sensitive-placeholder",
    })
    assert config.max_pages == 12
    assert config.chunk_size_tokens == 100
    assert config.chunk_overlap_tokens == 10
    assert config.ocr_enabled is True
    assert config.llm_timeout_seconds == 2.5
    assert config.llm_model == "fixture-model"
    assert "sensitive-placeholder" not in config.model_dump_json()


def test_empty_environment_uses_documented_proposal_defaults():
    config = AIConfig.from_env({})
    assert config.ocr_enabled is False
    assert config.llm_model == "gemini-3.5-flash-lite"
    assert config.llm_max_retries == 2
    assert config.max_document_bytes == 52428800


@pytest.mark.parametrize("key,value", [
    ("MAX_PAGES", "3.5"), ("OCR_ENABLED", "yes"),
    ("LLM_TIMEOUT_SECONDS", "not-a-number"), ("MAX_PAGES", "private-value"),
])
def test_invalid_environment_errors_name_the_key_without_echoing_its_value(key, value):
    with pytest.raises(ValueError) as caught:
        AIConfig.from_env({f"EDUMIND_AI_{key}": value})
    assert f"EDUMIND_AI_{key}" in str(caught.value)
    assert value not in str(caught.value)


def test_unknown_prefixed_key_is_not_silently_ignored():
    with pytest.raises(ValueError, match="Unknown AI configuration key"):
        AIConfig.from_env({"EDUMIND_AI_MAX_PAGE": "10"})


@pytest.mark.parametrize("values", [
    {"max_pages": 0}, {"max_document_bytes": True},
    {"chunk_size_tokens": 64, "chunk_overlap_tokens": 64},
    {"chunk_overlap_tokens": -1}, {"llm_timeout_seconds": float("nan")},
    {"llm_timeout_seconds": float("inf")}, {"llm_timeout_seconds": True},
    {"llm_max_retries": 6}, {"embedding_batch_size": 0},
])
def test_invalid_processing_policies_are_rejected(values):
    with pytest.raises(ValidationError):
        AIConfig(**values)


def test_configuration_is_frozen_and_typing_is_not_silently_coerced():
    config = AIConfig()
    with pytest.raises(ValidationError):
        config.max_pages = 10
    with pytest.raises(ValidationError):
        AIConfig(max_pages="10")
