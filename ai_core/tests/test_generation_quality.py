"""Offline generation and Quality Gate checks using source-backed fixtures."""

from edumind_ai_core.contracts.content import LearningContentCandidate
from edumind_ai_core.contracts.knowledge import EvidenceReference, KnowledgeUnit
from edumind_ai_core.contracts.source import SourceChunk, SourceSpan
from edumind_ai_core.embeddings import FixtureEmbeddingService
from edumind_ai_core.generation import GenerationPromptBuilder, SummaryGenerator
from edumind_ai_core.providers.fixture import FixtureLLMProvider
from edumind_ai_core.quality import ConceptCoverageEvaluator, DQSCalculator, QualityGateService
from edumind_ai_core.retrieval import LocalVectorStore, RetrievalService, SourceAwareRAGService


SOURCE_TEXT = "Cell is the basic unit of life."


def source_chunk() -> SourceChunk:
    return SourceChunk(
        chunk_id="chunk-cell",
        document_id="document-biology",
        text=SOURCE_TEXT,
        page_from=1,
        page_to=1,
        source_block_ids=("block-cell",),
        source_spans=(
            SourceSpan(
                block_id="block-cell",
                page_number=1,
                raw_start=0,
                raw_end=len(SOURCE_TEXT),
                chunk_start=0,
                chunk_end=len(SOURCE_TEXT),
            ),
        ),
        dataset_version="fixture-v1",
        pipeline_version="pipeline-v1",
    )


def source_evidence() -> EvidenceReference:
    chunk = source_chunk()
    return EvidenceReference(
        evidence_id="evidence-cell",
        document_id=chunk.document_id,
        source_chunk_id=chunk.chunk_id,
        quote=chunk.text,
        page_from=1,
        page_to=1,
        chunk_start=0,
        chunk_end=len(chunk.text),
        source_spans=chunk.source_spans,
        relevance="relevant_evidence",
        claim_status="supported_claim",
        support_method="exact_extractive",
    )


def source_unit() -> KnowledgeUnit:
    chunk = source_chunk()
    evidence = source_evidence()
    return KnowledgeUnit(
        knowledge_unit_id="knowledge-cell",
        concept_id="concept-cell",
        concept_name="Cell",
        unit_type="definition",
        content=chunk.text,
        topic="biology",
        difficulty="unknown",
        evidence_ids=(evidence.evidence_id,),
        source_chunk_ids=(chunk.chunk_id,),
        document_id=chunk.document_id,
        extraction_model="extractive-fixture-v1",
        prompt_version="knowledge-extraction-v1",
        validation_status="valid",
        dataset_version=chunk.dataset_version,
        pipeline_version=chunk.pipeline_version,
    )


def generated_summary() -> tuple[LearningContentCandidate, SourceChunk, KnowledgeUnit, EvidenceReference]:
    chunk = source_chunk()
    unit = source_unit()
    evidence = source_evidence()
    embedding = FixtureEmbeddingService()
    store = LocalVectorStore(embedding.get_model_metadata())
    retrieval = RetrievalService(embedding, store)
    retrieval.index_chunks(
        (chunk,),
        concepts_by_chunk={chunk.chunk_id: (unit.concept_id,)},
        evidence_by_chunk={chunk.chunk_id: (evidence.evidence_id,)},
    )
    context = SourceAwareRAGService(retrieval).retrieve(
        "What is a cell?",
        allowed_document_ids=(chunk.document_id,),
        evidence=(evidence,),
    )
    result = SummaryGenerator(FixtureLLMProvider()).generate((unit,), context)
    return result.candidate, chunk, unit, evidence


def test_source_aware_summary_generation_passes_complete_quality_gate():
    candidate, chunk, unit, evidence = generated_summary()
    report = QualityGateService().evaluate_set(
        (candidate,),
        knowledge_units=(unit,),
        evidence=(evidence,),
        chunks=(chunk,),
        reference_concept_ids=(unit.concept_id,),
        coverage_scope_id="biology-fixture",
    )

    assert report.candidate_count == report.accepted_count == 1
    assert report.rejected_count == report.needs_review_count == 0
    assert report.groundedness == report.concept_coverage.score == report.mean_dqs == 1.0
    assert candidate.lineage.prompt_version == "learning-content-v5-openai:summary"
    assert report.results[0].component_scores.model_dump() == {
        "grounding": 1.0,
        "completeness": 1.0,
        "consistency": 1.0,
        "coverage": 1.0,
        "uniqueness": 1.0,
        "format_validity": 1.0,
    }


def test_generation_prompt_enforces_grounding_and_mcq_pedagogy():
    candidate, chunk, unit, evidence = generated_summary()
    embedding = FixtureEmbeddingService()
    store = LocalVectorStore(embedding.get_model_metadata())
    retrieval = RetrievalService(embedding, store)
    retrieval.index_chunks((chunk,))
    context = SourceAwareRAGService(retrieval).retrieve(
        "Create a practice question", allowed_document_ids=(chunk.document_id,),
    )
    request = GenerationPromptBuilder().build(
        "mcq", (unit,), context, (evidence,),
        existing_candidates=(candidate,),
        generation_goal="Cells: create a different question",
        variation_index=3,
    )
    assert "exactly four" in request.system_instruction
    assert "plausible misconceptions about the same concept" in request.system_instruction
    assert "not merely the first unit" in request.system_instruction
    assert "existing_artifacts" in request.system_instruction
    assert request.user_data["variation_index"] == 3
    assert request.user_data["generation_goal"] == "Cells: create a different question"
    assert request.user_data["existing_artifacts"][0]["artifact_id"] == candidate.artifact_id
    mcq_schema = request.response_schema["$defs"]["MCQContent"]["properties"]
    assert "does not reveal the correct option" in mcq_schema["question_text"]["description"]
    assert "exact source-grounded explanation" in mcq_schema["explanation"]["description"].casefold()


def test_quality_gate_rejects_invalid_schema_and_keeps_it_in_report():
    _, chunk, unit, evidence = generated_summary()
    report = QualityGateService().evaluate_set(
        ({"artifact_id": "broken", "artifact_type": "summary"},),
        knowledge_units=(unit,),
        evidence=(evidence,),
        chunks=(chunk,),
    )

    assert report.candidate_count == report.rejected_count == 1
    assert report.invalid_schema_rate == 1.0
    assert report.results[0].hard_failures == ("invalid_candidate_schema",)
    assert report.results[0].dqs is None


def test_duplicate_candidate_reduces_uniqueness_and_dqs_without_hiding_results():
    candidate, chunk, unit, evidence = generated_summary()
    duplicate = candidate.model_copy(update={"artifact_id": "artifact-duplicate"})
    report = QualityGateService().evaluate_set(
        (candidate, duplicate),
        knowledge_units=(unit,),
        evidence=(evidence,),
        chunks=(chunk,),
        reference_concept_ids=(unit.concept_id,),
        coverage_scope_id="biology-fixture",
    )

    assert report.candidate_count == 2
    assert report.duplicate_rate == 0.5
    assert report.results[1].component_scores.uniqueness == 0.0
    assert report.results[1].dqs == 0.9
    assert report.results[1].duplicate_matches[0].status == "confirmed_duplicate"


def test_missing_coverage_stays_not_evaluated_and_prevents_full_dqs():
    candidate, chunk, unit, evidence = generated_summary()
    result = QualityGateService().evaluate(
        candidate,
        knowledge_units=(unit,),
        evidence=(evidence,),
        chunks=(chunk,),
        coverage=ConceptCoverageEvaluator().evaluate(
            (candidate,),
            None,
            scope_id=None,
        ),
    )

    assert result.validation_status == "needs_review"
    assert result.component_scores.coverage is None
    assert result.dqs is None
    assert result.metric_statuses["coverage"] == "not_evaluated"


def test_dqs_requires_all_six_components():
    assert DQSCalculator.calculate(
        {
            "grounding": 1.0,
            "completeness": 1.0,
            "consistency": 1.0,
            "coverage": 1.0,
            "uniqueness": 1.0,
            "format_validity": 1.0,
        }
    ) == 1.0
    assert DQSCalculator.calculate({"grounding": 1.0}) is None
