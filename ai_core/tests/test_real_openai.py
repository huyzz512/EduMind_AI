"""Commercial OpenAI inference runs only after an explicit environment opt-in."""

import json
import os

import pytest
from pydantic import SecretStr

from edumind_ai_core.contracts.source import SourceChunk
from edumind_ai_core.evidence.linking import EvidenceReferenceValidator
from edumind_ai_core.knowledge.extraction import KnowledgeExtractionService
from edumind_ai_core.providers.base import LLMRequest
from edumind_ai_core.providers.openai import OpenAIProvider, OpenAIProviderConfig
from edumind_ai_core.v2.provider import ModelProfile, TaskProvider, check_request_budget


def authorized_key() -> str:
    if os.environ.get("EDUMIND_RUN_REAL_OPENAI") != "1":
        pytest.skip("Requires explicit paid-inference authorization")
    key = os.environ.get("OPENAI_API_KEY")
    if not key:
        pytest.skip("No OpenAI credential is configured")
    return key


@pytest.mark.real_api
def test_optional_real_openai_extraction_smoke():
    authorized_key()
    config = OpenAIProviderConfig.from_env().model_copy(update={"max_retries": 0, "store": False})
    chunk = SourceChunk(
        chunk_id="real-smoke-developer-source", document_id="developer-authored-smoke",
        text="TCP is a transport protocol. UDP is a datagram protocol.",
        page_from=1, page_to=1, source_block_ids=("developer-source-block",),
        dataset_version="real-smoke-synthetic-source",
    )
    result = KnowledgeExtractionService(OpenAIProvider(config)).extract(
        (chunk,), permission_status="permitted", topic="networks")
    assert result.mode == "real_model" and result.units and result.evidence
    for reference in result.evidence:
        EvidenceReferenceValidator().validate(reference, (chunk,))


@pytest.mark.real_api
def test_optional_real_openai_structured_provider_smoke():
    key = authorized_key()
    model = os.environ.get("EDUMIND_AI_LLM_MODEL", "gpt-4o-mini")
    profile = ModelProfile(
        task="qa", model=model, reasoning_effort="low",
        context_tokens=1000, max_output_tokens=256, max_retries=0,
    )
    provider = TaskProvider(api_key=SecretStr(key), profiles={"qa": profile})
    request = LLMRequest(
        task="v2_synthetic_smoke",
        system_instruction="Use only the supplied statement.",
        user_data={"statement": "A pointer stores a memory address.",
                   "question": "What does a pointer store?"},
        response_schema={
            "type": "object", "properties": {"answer": {"type": "string"}},
            "required": ["answer"], "additionalProperties": False,
        },
        prompt_version="v3-synthetic-openai-smoke",
    )
    assert check_request_budget(request, profile, provider.counter("qa")) > 0
    result = provider.generate("qa", request)
    assert result.metadata.mode == "real_model"
    assert "memory address" in json.loads(result.text)["answer"].lower()
