"""Commercial inference runs only after a separate explicit environment opt-in."""

import os
import json

import pytest

from edumind_ai_core.contracts.source import SourceChunk
from edumind_ai_core.evidence.linking import EvidenceReferenceValidator
from edumind_ai_core.knowledge.extraction import KnowledgeExtractionService
from edumind_ai_core.providers.gemini import GeminiProvider, GeminiProviderConfig
from edumind_ai_core.providers.base import LLMRequest
from edumind_ai_core.v2.provider import ModelProfile, TaskProvider, check_request_budget
from edumind_ai_core.v2.contracts import (GenerationInput, GenerationScope,
                                          PreparationIdentity, PreparationInput)
from edumind_ai_core.v2.preparation import KnowledgePreparer, MemoryPreparationRepository
from edumind_ai_core.v2.generation import TaskSpecificGenerator
from edumind_ai_core.v2.quality import (ProviderPedagogicalCritic, ProviderSemanticJudge,
                                        QualityGateV2, QualityRunner, public_artifact)
from hashlib import sha256
from pydantic import SecretStr


@pytest.mark.real_api
def test_optional_real_gemini_extraction_smoke():
    if os.environ.get("EDUMIND_RUN_REAL_GEMINI") != "1":
        pytest.skip("Requires explicit paid-inference authorization and Gemini credentials")
    config = GeminiProviderConfig.from_env().model_copy(update={"max_retries": 0})
    chunk = SourceChunk(chunk_id="real-smoke-developer-source", document_id="developer-authored-smoke",
        text="TCP is a transport protocol. UDP is a datagram protocol.", page_from=1, page_to=1,
        source_block_ids=("developer-source-block",), dataset_version="real-smoke-synthetic-source")
    result = KnowledgeExtractionService(GeminiProvider(config)).extract((chunk,), permission_status="permitted", topic="networks")
    assert result.mode == "real_model"
    assert result.units and result.evidence and result.status != "invalid"
    assert result.provider_metadata.mode == "real_model"
    for reference in result.evidence:
        EvidenceReferenceValidator().validate(reference, (chunk,))


@pytest.mark.real_api
def test_optional_real_v2_token_count_and_structured_provider_smoke():
    if os.environ.get("EDUMIND_RUN_REAL_GEMINI") != "1":
        pytest.skip("Requires explicit paid-inference authorization and Gemini credentials")
    key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
    if not key:
        pytest.skip("No Gemini credential is configured")
    model = os.environ.get("EDUMIND_AI_LLM_MODEL", "gemini-3.5-flash-lite")
    profile = ModelProfile(task="qa", model=model, thinking_level="minimal",
                           context_tokens=1000, max_output_tokens=256, max_retries=0)
    provider = TaskProvider(api_key=SecretStr(key), profiles={"qa": profile})
    request = LLMRequest(task="v2_synthetic_smoke",
                         system_instruction="Reply with JSON only. Use only the supplied statement.",
                         user_data={"statement": "A pointer stores a memory address.",
                                    "question": "What does a pointer store?"},
                         response_schema={"type": "object", "properties": {"answer": {"type": "string"}},
                                          "required": ["answer"]},
                         prompt_version="v2-synthetic-smoke")
    assert check_request_budget(request, profile, provider.counter("qa")) > 0
    result = provider.generate("qa", request)
    assert result.metadata.mode == "real_model"
    assert "memory address" in json.loads(result.text)["answer"].lower()


@pytest.mark.real_api
def test_optional_real_v2_synthetic_summary_pipeline_smoke():
    if os.environ.get("EDUMIND_RUN_REAL_GEMINI") != "1":
        pytest.skip("Requires explicit paid-inference authorization and Gemini credentials")
    key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
    if not key:
        pytest.skip("No Gemini credential is configured")
    model = os.environ.get("EDUMIND_AI_LLM_MODEL", "gemini-3.5-flash-lite")
    profiles = {task: ModelProfile(task=task, model=model, thinking_level="minimal",
                                   context_tokens=12000, max_output_tokens=4096,
                                   max_retries=0) for task in ("extraction", "summary", "critic")}
    provider = TaskProvider(api_key=SecretStr(key), profiles=profiles)
    source = SourceChunk(chunk_id="v2-synthetic-chunk", document_id="v2-synthetic-document",
                         text="A pointer stores a memory address. Dereferencing a pointer accesses the value at that address.",
                         heading="Pointers", section="Pointers", page_from=1, page_to=1,
                         source_block_ids=("v2-synthetic-block",), dataset_version="real-smoke-synthetic-source")
    identity = PreparationIdentity(document_id=source.document_id,
                                   document_hash=sha256(source.text.encode("utf-8")).hexdigest(),
                                   chunking_version="synthetic-v1", embedding_revision="none-synthetic",
                                   extraction_model=model, extraction_prompt_version="knowledge-extraction-v4")
    prepared = KnowledgePreparer(provider=provider, counter=provider.counter("extraction"),
                                 profile=profiles["extraction"],
                                 repository=MemoryPreparationRepository()).prepare(
        PreparationInput(identity=identity, chunks=(source,), allow_external_processing=True,
                         authorized_document_ids=(source.document_id,)))
    assert prepared.status == "ready" and prepared.units
    gate = QualityGateV2(judge=ProviderSemanticJudge(provider),
                         critic=ProviderPedagogicalCritic(provider))
    generator = TaskSpecificGenerator(provider=provider, counters={"summary": provider.counter("summary")},
                                      profiles=profiles, quality=QualityRunner(gate))
    output = generator.generate(
        GenerationInput(document_id=source.document_id, kind="summary",
                        scope=GenerationScope(kind="document"),
                        query="Summarize pointer storage and dereferencing.",
                        language="en", allow_external_processing=True),
        prepared, chunks=(source,), authorized_document_ids=(source.document_id,))
    assert output.artifact.kind == "summary" and output.provider_runs
    assert all(run.mode == "real_model" for run in output.provider_runs)
    assert (public_artifact(output.artifact, output.validation) is not None) == (
        output.validation.status == "accepted")
