"""Commercial inference runs only after a separate explicit environment opt-in."""

import os

import pytest

from edumind_ai_core.contracts.source import SourceChunk
from edumind_ai_core.evidence.linking import EvidenceReferenceValidator
from edumind_ai_core.knowledge.extraction import KnowledgeExtractionService
from edumind_ai_core.providers.gemini import GeminiProvider, GeminiProviderConfig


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
