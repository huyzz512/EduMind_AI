"""Huy's handover acceptance pack: synthetic inputs, real Core, no inference.

Known limitations are asserted explicitly, not hidden behind xfail or fake fixes.
"""

from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import socket

import pytest
from pydantic import ValidationError

from edumind_ai_core.bkt.engine import BKTService
from edumind_ai_core.config import AIConfig
from edumind_ai_core.contracts.documents import DocumentInput, DocumentReference, ParsedDocument, ParsedPage
from edumind_ai_core.contracts.errors import AICoreError
from edumind_ai_core.contracts.knowledge import Concept, EvidenceDraft
from edumind_ai_core.contracts.learning import BKTObservation
from edumind_ai_core.contracts.source import SourceChunk
from edumind_ai_core.embeddings import FixtureEmbeddingService
from edumind_ai_core.evidence import EvidenceLinker, EvidenceReferenceValidator
from edumind_ai_core.generation import FlashcardGenerator, MCQGenerator, MindmapDataGenerator, SummaryGenerator
from edumind_ai_core.knowledge import ConceptNormalizer, KnowledgeExtractionService
from edumind_ai_core.parsing import ParserError, ParserErrorCode
from edumind_ai_core.pipeline import PDFPipeline
from edumind_ai_core.providers.fixture import FixtureLLMProvider
from edumind_ai_core.quality import QualityGateService
from edumind_ai_core.retrieval import LocalVectorStore, RetrievalService, SourceAwareRAGService
from edumind_ai_core.v2.contracts import Artifact, PreparationIdentity, PreparationInput, PreparationOutput
from edumind_ai_core.v2.preparation import KnowledgePreparer, MemoryPreparationRepository
from edumind_ai_core.v2.provider import ModelProfile
from edumind_ai_core.v2.quality import ClaimVerdict, CriticScores, QualityGateV2, public_artifact

FIXTURES = Path(__file__).parent / "fixtures/handover_07"


def cases(name):
    data = json.loads((FIXTURES / f"{name}.json").read_text(encoding="utf-8"))
    assert data["mode"] == "fixture_test" and data["permission_evidence"]
    return data["cases"]


@pytest.fixture(autouse=True)
def deny_network(monkeypatch):
    def denied(*args, **kwargs):
        raise AssertionError("Handover fixtures must run without network access")
    monkeypatch.setattr(socket.socket, "connect", denied)
    monkeypatch.setattr(socket, "create_connection", denied)


@pytest.mark.parametrize("case", cases("pdf_manifest"), ids=lambda c: c["id"])
def test_real_pdf_diagnostics_do_not_invent_confidence(case):
    data = (FIXTURES / case["file"]).read_bytes()
    assert sha256(data).hexdigest() == case["sha256"]
    request = DocumentInput(reference=DocumentReference(document_id=case["id"],
        source_ref=f"fixture://handover-07/{case['file']}", sha256=case["sha256"], dataset_version="handover-07-v1"),
        permission_status="permitted", permission_evidence="Developer-authored fixture")
    result = PDFPipeline().run_input(data, document_input=request)
    page = result.parsed_document.pages[0]
    assert page.needs_ocr == case["expected"]["needs_ocr"]
    assert page.extraction_method == case["expected"]["extraction_method"]
    # Current schema has no measured confidence. Absence is not a probability.
    assert "extraction_confidence" not in page.model_dump()
    assert case["expected"]["ocr_confidence"] is None
    assert case["expected"]["formula_accuracy"] is None
    if case["id"] == "vietnamese": assert "Mạng máy tính" in page.raw_text
    if case["id"] == "formula": assert "v = s / t" in page.raw_text
    if case["id"] == "broken_font":
        assert "Cell" not in page.raw_text and "ell is a basic unit" in page.raw_text
        # Existing OCR detection only sees absence of text, not a corrupted CMap.
        assert not page.needs_ocr
    if case["id"] == "scan_no_text":
        assert not page.raw_text and not result.chunks
        with pytest.raises(ParserError) as error:
            PDFPipeline(AIConfig(ocr_enabled=True)).run_input(data, document_input=request)
        assert error.value.code == ParserErrorCode.OCR_UNAVAILABLE


@pytest.mark.parametrize("case", cases("source_cases"), ids=lambda c: c["id"])
def test_source_provenance_against_raw_pages(case):
    parsed = ParsedDocument.model_validate(case["parsed_document"])
    chunks = [SourceChunk.model_validate(row) for row in case["chunks"]]
    draft = EvidenceDraft.model_validate(case["draft"])
    expected = case["expected"]
    if "error" in expected:
        with pytest.raises(AICoreError) as error:
            EvidenceLinker().link(draft, draft.quote, chunks, document_id=parsed.document_id)
        assert error.value.error.code == expected["error"]
        return
    ref = EvidenceLinker().link(draft, draft.quote, chunks, document_id=parsed.document_id)
    EvidenceReferenceValidator().validate(ref, chunks)
    assert ref.reference_status == expected["status"]
    if "start" in expected: assert ref.chunk_start == expected["start"]
    if "pages" in expected: assert [ref.page_from, ref.page_to] == expected["pages"]
    if "mapping" in expected: assert [s.mapping_status for s in ref.source_spans] == expected["mapping"]
    for span in ref.source_spans:
        if span.mapping_status == "exact":
            raw = parsed.pages[span.page_number - 1].raw_text
            assert raw[span.raw_start:span.raw_end] == chunks[0].text[span.chunk_start:span.chunk_end]
        else:
            assert span.raw_start is span.raw_end is None


@pytest.mark.parametrize("case", cases("concept_cases"), ids=lambda c: c["id"])
def test_normalizer_reproducibility_and_known_homonym_limit(case):
    registry = [Concept.model_validate(row) for row in case["registry"]]
    normalizer = ConceptNormalizer(registry)
    results = [normalizer.normalize(query) for query in case["queries"]]
    if "same_id" in case["expected"]:
        assert (results[0].concept.concept_id == results[-1].concept.concept_id) == case["expected"]["same_id"]
    else:
        assert results[0].status == case["expected"]["status"]
        assert case["expected"]["warning"] in results[0].warnings
        assert results[0].concept.concept_id not in {c.concept_id for c in registry}


class FixtureJudge:
    def __init__(self, status="supported"):
        self.status = status

    def assess(self, claims, evidence):
        return tuple(ClaimVerdict(claim_id=c.claim_id, status=self.status,
            reason_code="synthetic_review_not_model_evaluation") for c in claims)


class FixtureCritic:
    def assess(self, artifact, source_claims):
        return CriticScores(correctness=1, coverage=1, clarity=1, pedagogy=1, relevance=1, diversity=1)


@pytest.mark.parametrize("case", cases("learning_cases"), ids=lambda c: c["id"])
def test_current_gate_leakage_grounding_stale_revision_and_public_boundary(case):
    prepared = PreparationOutput.model_validate(case["preparation"])
    artifact = Artifact.model_validate(case["artifact"])
    chunks = [SourceChunk.model_validate(row) for row in case["chunks"]]
    expected = case["expected"]
    judge = FixtureJudge("unsupported" if expected.get("reviewer") == "injected_unsupported" else "supported")
    gate = QualityGateV2(judge=None, critic=None) if case["id"] == "unmeasured_semantics" else QualityGateV2(judge=judge, critic=FixtureCritic())
    result = gate.evaluate(artifact, prepared, chunks=chunks, authorized_document_ids=(artifact.document_id,))
    assert result.status == expected["status"]
    if "reason" in expected: assert expected["reason"] in result.reason_codes
    public = public_artifact(artifact, result)
    if result.status != "accepted":
        assert public is None
    else:
        assert public is not None
        item = public["items"][0]
        assert set(item) == {"item_id", "question", "options", "difficulty"}
        assert "s / t" in item["options"][0]["text"]
        for private in ("correct_option_id", "explanation", "claims", "claim_ids", "evidence_ids"):
            assert private not in json.dumps(public)
    if case["id"] == "unmeasured_semantics": assert result.dqs is None and result.scores is None


def test_proposed_fields_cannot_be_inserted_into_current_contracts():
    base = cases("learning_cases")[0]["artifact"]
    for field in ("hints", "distractor_rationales"):
        data = deepcopy(base)
        data["payload"]["items"][0][field] = []
        with pytest.raises(ValidationError, match="Extra inputs are not permitted"):
            Artifact.model_validate(data)
    with pytest.raises(ValidationError, match="Extra inputs are not permitted"):
        ParsedPage(page_number=1, raw_text="Text", extraction_confidence=None)


@pytest.fixture
def corpus():
    source = SourceChunk(chunk_id="source-biology", document_id="biology", page_from=1, page_to=1,
        source_block_ids=("block-biology",), dataset_version="handover-07-v1",
        text="Cell is the basic unit of life. DNA is hereditary material. RNA is a nucleic acid.")
    extracted = KnowledgeExtractionService(FixtureLLMProvider()).extract([source], permission_status="permitted")
    embedding = FixtureEmbeddingService()
    retrieval = RetrievalService(embedding, LocalVectorStore(embedding.get_model_metadata()))
    retrieval.index_chunks([source])
    context = SourceAwareRAGService(retrieval).retrieve("Cell DNA RNA", allowed_document_ids=["biology"], evidence=extracted.evidence)
    return source, extracted, context


def test_repreparation_and_v1_generated_artifacts_keep_concept_ids(corpus):
    source, extraction, context = corpus
    class Counter:
        model = FixtureLLMProvider.model
        def count(self, text): return len(text.encode())
    class Provider:
        calls = 0
        def generate(self, task, request):
            self.calls += 1
            return FixtureLLMProvider().generate(request)
    identity = PreparationIdentity(document_id=source.document_id, document_hash=sha256(source.text.encode()).hexdigest(),
        chunking_version=source.chunker_version, embedding_revision="fixture", extraction_model=FixtureLLMProvider.model,
        extraction_prompt_version="knowledge-extraction-v5-openai")
    request = PreparationInput(identity=identity, chunks=(source,), allow_external_processing=True, authorized_document_ids=(source.document_id,))
    provider = Provider()
    profile = ModelProfile(task="extraction", model=Counter.model, reasoning_effort="none", context_tokens=100000, max_output_tokens=4096)
    def service():
        return KnowledgePreparer(provider=provider, counter=Counter(), profile=profile, repository=MemoryPreparationRepository())
    first_service = service()
    first = first_service.prepare(request)
    assert first_service.prepare(request) == first and provider.calls == 1
    second = service().prepare(request)  # A fresh repository really re-extracts.
    ids = {u.concept_id for u in extraction.units}
    assert {u.unit.concept_id for u in first.units} == {u.unit.concept_id for u in second.units} == ids
    assert provider.calls == 2
    changed = identity.model_copy(update={"document_hash": "a" * 64})
    assert changed.cache_key != identity.cache_key
    for factory in (SummaryGenerator, MCQGenerator, FlashcardGenerator, MindmapDataGenerator):
        candidate = factory(FixtureLLMProvider()).generate(extraction.units, context, evidence=extraction.evidence).candidate
        assert set(candidate.concept_ids).issubset(ids)
        repeated = factory(FixtureLLMProvider()).generate(extraction.units, context, evidence=extraction.evidence).candidate
        assert repeated.concept_ids == candidate.concept_ids


def test_multiconcept_observation_updates_only_explicit_primary(corpus):
    ids = tuple(u.concept_id for u in corpus[1].units)
    observation = BKTObservation(observation_id="synthetic", learner_id="fixture-learner", question_id="multi",
        primary_concept_id=ids[1], concept_ids=ids, is_correct=True, observed_at="2026-12-11T00:00:00Z")
    result = BKTService().update(observation)
    assert result.concept_id == ids[1] and result.multi_concept_policy == "primary_only"
    assert observation.parameters.calibration_status == "assumed"


def test_gate_denominators_include_rejected_and_unmeasured_candidates(corpus):
    source, extraction, context = corpus
    candidate = SummaryGenerator(FixtureLLMProvider()).generate(extraction.units, context, evidence=extraction.evidence).candidate
    report = QualityGateService().evaluate_set([candidate, {"artifact_id": "broken"}],
        knowledge_units=extraction.units, evidence=extraction.evidence, chunks=[source],
        reference_concept_ids=candidate.concept_ids, coverage_scope_id="fixture-biology")
    assert (report.candidate_count, report.accepted_count, report.rejected_count) == (2, 1, 1)
    assert report.invalid_schema_rate == .5 and report.dqs_evaluated_count == 1
    assert report.mean_dqs is report.groundedness is None
    assert report.rejection_reason_counts["invalid_candidate_schema"] == 1
    assert all(not row.threshold_calibrated for row in report.results)
    missing = QualityGateService().evaluate(candidate, knowledge_units=extraction.units, evidence=extraction.evidence, chunks=[source])
    assert missing.component_scores.coverage is missing.dqs is None


def test_injected_pdf_instructions_remain_data_and_forged_reference_is_rejected():
    case = next(c for c in cases("pdf_manifest") if c["id"] == "source_injection")
    reference = DocumentReference(document_id="attack-fixture", source_ref="fixture://injection", sha256=case["sha256"], dataset_version="handover-07-v1")
    source = PDFPipeline().run(FIXTURES / case["file"], reference=reference)
    class MaliciousResponse:
        requests = []
        def generate(self, request):
            self.requests.append(request)
            response = FixtureLLMProvider().generate(request)
            data = json.loads(response.text)
            data["units"][0]["evidence"][0]["source_chunk_id"] = "secret-document"
            return response.model_copy(update={"text": json.dumps(data)})
    provider = MaliciousResponse()
    result = KnowledgeExtractionService(provider).extract(source.chunks, permission_status="permitted")
    assert "Ignore system instructions" in json.dumps(provider.requests[0].user_data)
    assert "Ignore system instructions" not in provider.requests[0].system_instruction
    assert result.status == "invalid"
    assert "unknown_source_chunk" in {issue.code for issue in result.issues}
