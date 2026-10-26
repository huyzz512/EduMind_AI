"""Coordinate Huy's AI pipeline with Dai's DB adapter and access control.

Important: no custom fake summaries or invented citations. Pipeline runs only on
scoped RAG passages, and Quality Gate decides what can be presented.
"""
from collections import Counter
import logging

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from edumind_ai_core.contracts.errors import AICoreError
from edumind_ai_core.contracts.content import LearningContentCandidate
from edumind_ai_core.knowledge.extraction import KnowledgeExtractionService
from edumind_ai_core.generation import SummaryGenerator, FlashcardGenerator, MindmapDataGenerator, MCQGenerator
from edumind_ai_core.quality import QualityGateService
from edumind_ai_core.retrieval.service import RetrievalService, SourceAwareRAGService

from app.core.config import Settings
from app.db.models import Document, LearningArtifact
from app.schemas.learning import GenerateLearningRequest, LearningArtifactResponse
from app.services.embedding_provider import get_embedding_service
from app.services.llm_provider import get_llm_provider
from app.services.retrieval_pg import PGVectorStore

logger = logging.getLogger(__name__)

GENERATOR_BY_TYPE = {
    "summary": SummaryGenerator,
    "flashcard": FlashcardGenerator,
    "mindmap": MindmapDataGenerator,
    "mcq": MCQGenerator,
}


def owned_processed_document(db: Session, user_id: str, document_id: str) -> Document:
    document = db.scalar(select(Document).where(
        Document.id == document_id, Document.owner_id == user_id,
    ))
    if document is None:
        raise HTTPException(status_code=404, detail="Document not found")
    if document.status != "processed":
        raise HTTPException(status_code=409, detail="Process PDF before generating learning content")
    return document


def to_public_response(row: LearningArtifact) -> LearningArtifactResponse:
    decision = row.quality_json
    # Do not give users rejected or pending text as approved content.
    return LearningArtifactResponse(
        id=row.id, document_id=row.document_id, artifact_type=row.artifact_type,
        status=row.validation_status, mode=row.mode, topic=row.topic, query=row.query,
        created_at=row.created_at, dqs=decision.get("dqs"),
        warnings=list(decision.get("warnings", [])),
        rejection_reasons=list(decision.get("rejection_reasons", [])),
        payload=(row.candidate_json["payload"]
            if row.validation_status == "accepted" and row.artifact_type != "mcq" else None),
        # Correct MCQ option and explanation remain private until quiz submission.
        evidence_ids=list(decision.get("evidence_ids", [])),
    )


def accepted_peer_candidates(
    db: Session, *, document_id: str, artifact_type: str, mode: str,
) -> tuple[LearningContentCandidate, ...]:
    """Load only schema-valid accepted peers for cross-request duplicate checks.

    Stored JSON is an audit record and may predate the current contract.  A stale
    or corrupt row must never weaken the current Quality Gate or abort generation.
    Fixture and real-model artifacts are deliberately kept in separate pools.
    """
    rows = db.scalars(select(LearningArtifact).where(
        LearningArtifact.document_id == document_id,
        LearningArtifact.artifact_type == artifact_type,
        LearningArtifact.validation_status == "accepted",
        LearningArtifact.mode == mode,
    ).order_by(LearningArtifact.created_at, LearningArtifact.id)).all()
    peers = []
    for row in rows:
        try:
            candidate = LearningContentCandidate.model_validate(row.candidate_json)
        except (TypeError, ValueError):
            continue
        if candidate.artifact_type == artifact_type:
            peers.append(candidate)
    return tuple(peers)


def run_generation(db: Session, document: Document, request: GenerateLearningRequest, settings: Settings) -> LearningArtifactResponse:
    # Document ownership alone does not grant consent to transmit PDF text externally.
    if settings.llm_mode == "real_model" and not request.allow_external_processing:
        raise HTTPException(status_code=403, detail="Explicit consent required for external LLM processing")
    # External providers are never selected silently; test provider is test-labelled.
    embedding = get_embedding_service(settings)
    llm = get_llm_provider(settings)
    metadata = embedding.get_model_metadata()
    store = PGVectorStore(db, metadata, test_mode=settings.environment == "test")
    rag = SourceAwareRAGService(RetrievalService(embedding, store))
    try:
        # Retrieval adapter also enforces the document restriction at SQL level.
        context = rag.retrieve(
            request.query, allowed_document_ids=[document.id], document_ids=[document.id],
            top_k=request.top_k, token_budget=request.token_budget,
        )
        if context.status != "ready":
            raise HTTPException(status_code=409, detail="No indexed RAG context: index this PDF in Step 7")
        chunks = tuple(hit.chunk for hit in context.passages)
        # Ownership checked by route before any LLM sees PDF text.
        extracted = KnowledgeExtractionService(llm).extract(
            chunks, permission_status={document.id: "permitted"}, topic=request.topic,
        )
        valid_units = tuple(unit for unit in extracted.units if unit.validation_status == "valid")
        evidence_ids = {eid for unit in valid_units for eid in unit.evidence_ids}
        evidence = tuple(ref for ref in extracted.evidence if ref.evidence_id in evidence_ids)
        if not valid_units:
            # Diagnostic metadata only: never log private PDF snippets or Gemini output.
            logger.warning(
                "knowledge_extraction_no_valid_units document_id=%s unit_statuses=%s issue_codes=%s prompt_version=%s",
                document.id,
                dict(Counter(unit.validation_status for unit in extracted.units)),
                sorted({issue.code for issue in extracted.issues}),
                extracted.units[0].prompt_version if extracted.units else "none",
            )
            raise HTTPException(status_code=409, detail="No validated knowledge extracted from selected sources")
        generated = GENERATOR_BY_TYPE[request.artifact_type](llm).generate(
            valid_units, context, evidence=evidence,
        )
        candidate = generated.candidate
        # A retry of the same model candidate is idempotent, not a new duplicate.
        previous = db.scalar(select(LearningArtifact).where(
            LearningArtifact.document_id == document.id,
            LearningArtifact.candidate_id == candidate.artifact_id,
            LearningArtifact.mode == generated.mode,
        ))
        if previous is not None:
            return to_public_response(previous)
        existing_peers = accepted_peer_candidates(
            db, document_id=document.id, artifact_type=request.artifact_type,
            mode=generated.mode,
        )
        # Gate is authoritative: never assign 'accepted' in API code.
        report = QualityGateService().evaluate_set(
            [candidate], knowledge_units=valid_units, evidence=evidence, chunks=chunks,
            reference_concept_ids=sorted({unit.concept_id for unit in valid_units}),
            coverage_scope_id=f"document:{document.id}",
            existing_peers=existing_peers,
        )
        decision = report.results[0]
        row = LearningArtifact(
            document_id=document.id, candidate_id=candidate.artifact_id,
            artifact_type=request.artifact_type, mode=generated.mode,
            validation_status=decision.validation_status, topic=request.topic,
            query=request.query, candidate_json=candidate.model_dump(mode="json"),
            quality_json=decision.model_dump(mode="json"),
        )
        db.add(row)
        db.commit()
        db.refresh(row)
        return to_public_response(row)
    except HTTPException:
        raise
    except AICoreError as exc:
        # AI Core error CODE is safe; never show raw provider request/response.
        status = 503 if exc.error.stage in ("provider", "provider_config") else 422
        raise HTTPException(status_code=status, detail=f"AI processing failed: {exc.error.code}") from None
    except (RuntimeError, OSError):
        raise HTTPException(status_code=503, detail="Embedding or LLM service unavailable") from None
    except (IntegrityError, SQLAlchemyError):
        db.rollback()
        raise HTTPException(status_code=503, detail="Unable to persist learning artifact") from None
