"""One registry for exported integration schemas and offline example payloads."""

from ..config import AIConfig
from .dataset import DatasetDocument, DatasetManifest
from .documents import DocumentInput, DocumentReference, ParsedDocument
from .source import SourceChunk
from .knowledge import Concept, EvidenceReference, KnowledgeUnit
from .retrieval import EmbeddingMetadata, RetrievalResult, RAGContext, VectorIndexSnapshot
from .content import LearningContentCandidate
from .quality import DataQualityReport, QualityGateResult
from .learning import BKTObservation, BKTMasteryResult, RecommendationRequest, RecommendationResult
from .errors import AIError
from ..dataset.validation import DataPreparationReport
from ..dataset.files import DatasetFileReport
from ..evaluation.gold import GoldDataset, GoldRecord, HumanEvaluationRecord
from ..evaluation.benchmark import BenchmarkConfig, BenchmarkAnswer
from ..knowledge.extraction import ExtractionResult

SCHEMA_MODELS = (
    AIConfig, DocumentInput, DocumentReference, ParsedDocument, DatasetDocument,
    DatasetManifest, DataPreparationReport, DatasetFileReport, SourceChunk, Concept,
    KnowledgeUnit, EvidenceReference, EmbeddingMetadata, RetrievalResult, RAGContext,
    VectorIndexSnapshot, LearningContentCandidate, QualityGateResult, DataQualityReport,
    BKTObservation, BKTMasteryResult, RecommendationRequest, RecommendationResult,
    AIError, GoldDataset, GoldRecord, HumanEvaluationRecord, BenchmarkConfig,
    BenchmarkAnswer, ExtractionResult,
)


def contract_examples() -> dict:
    """Twelve real serialized outputs of the developer-fixture service chain."""
    from datetime import datetime, timezone
    from hashlib import sha256
    from ..cli.demo import synthetic_pdf
    from ..pipeline import PDFPipeline
    from ..providers.fixture import FixtureLLMProvider
    from ..embeddings import FixtureEmbeddingService
    from ..knowledge.extraction import KnowledgeExtractionService
    from ..generation import SummaryGenerator
    from ..quality import QualityGateService
    from ..retrieval import LocalVectorStore, RetrievalService, SourceAwareRAGService
    from ..bkt.engine import BKTService
    from ..recommendation.service import RecommendationService
    from .learning import RecommendationQuestion

    data = synthetic_pdf()
    reference = DocumentReference(document_id="developer-fixture", source_ref="developer-authored-example",
        sha256=sha256(data).hexdigest(), dataset_version="contract-fixture-v1")
    document_input = DocumentInput(reference=reference, permission_status="permitted",
        permission_evidence="Developer-authored synthetic fixture; not a research corpus")
    pdf = PDFPipeline().run_input(data, document_input=document_input)
    extraction = KnowledgeExtractionService(FixtureLLMProvider()).extract(pdf.chunks, permission_status="permitted", topic="networks")
    embedding = FixtureEmbeddingService()
    retrieval = RetrievalService(embedding, LocalVectorStore(embedding.get_model_metadata()))
    retrieval.index_chunks(pdf.chunks)
    result = retrieval.retrieve("What is TCP?", document_ids=[reference.document_id])
    context = SourceAwareRAGService(retrieval).retrieve("What is TCP?", allowed_document_ids=[reference.document_id], evidence=extraction.evidence)
    candidate = SummaryGenerator(FixtureLLMProvider()).generate(extraction.units, context, evidence=extraction.evidence).candidate
    quality = QualityGateService().evaluate_set([candidate], knowledge_units=extraction.units,
        evidence=extraction.evidence, chunks=pdf.chunks, reference_concept_ids=candidate.concept_ids,
        coverage_scope_id="developer-fixture-artifact-set")
    observation = BKTObservation(observation_id="example-observation", learner_id="simulated-learner",
        question_id="example-question", primary_concept_id=candidate.concept_ids[0], is_correct=True,
        observed_at=datetime(2026, 1, 1, tzinfo=timezone.utc))
    mastery = BKTService().update(observation)
    recommendation = RecommendationService().recommend(RecommendationRequest(learner_id="simulated-learner", requested_count=1),
        [RecommendationQuestion(question_id="example-question", primary_concept_id=mastery.concept_id, validation_status="accepted")],
        {mastery.concept_id: mastery.mastery_next})
    return {type(value).__name__: value for value in (
        document_input, pdf.parsed_document, pdf.chunks[0], extraction.units[0], extraction.evidence[0],
        result, candidate, quality.results[0], observation, mastery, recommendation,
        AIError(code="example_error", message="Developer-defined error example", stage="example"),
    )}
