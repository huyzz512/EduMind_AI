"""Owner/revision/model scoped accepted-content reuse before any LLM invocation."""
from hashlib import sha256
import json

from sqlalchemy import select
from app.db.models import LearningArtifact
from app.services.context_budget import BUDGET_VERSION
from app.services.quality_review import REVIEW_PROMPT_VERSION
from app.services.flashcard_admission import has_distinct_flashcard_answer
from edumind_ai_core.contracts.content import FlashcardContent
from edumind_ai_core.contracts.content import LearningContentCandidate
from edumind_ai_core.contracts.errors import AICoreError
from edumind_ai_core.contracts.knowledge import EvidenceReference
from edumind_ai_core.evidence.linking import EvidenceReferenceValidator
from edumind_ai_core.generation.services import GenerationPromptBuilder
from edumind_ai_core.knowledge.extraction import ExtractionPromptBuilder


def context_cache_key(document, request, chunks, settings, *, objective_id=None):
    base = {"chunk_ids": sorted(chunk.chunk_id for chunk in chunks),
            "topic": request.topic, "artifact_type": request.artifact_type}
    source_hash = sha256(json.dumps(base, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    identity = {"source_context_hash": source_hash,
        "document_id": document.id, "document_hash": document.sha256,
        "chunks": sorted((chunk.chunk_id, chunk.content_sha256) for chunk in chunks),
        "query": request.query, "variation_index": request.variation_index,
        "mode": settings.llm_mode, "model": settings.learning_llm_model or settings.llm_model,
        "extraction_model": settings.extraction_model, "embedding_revision": settings.bge_model_revision,
        "budget": settings.max_context_tokens, "budget_version": BUDGET_VERSION,
        "generation_prompt": GenerationPromptBuilder.version,
        "extraction_prompt": ExtractionPromptBuilder.version,
        "semantic_review": settings.quality_semantic_review_enabled,
        "review_model": settings.review_llm_model, "review_prompt_version": REVIEW_PROMPT_VERSION,
        "objective_id": objective_id}
    key = sha256(json.dumps(identity, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    return source_hash, key


def accepted_context_cache(db, document, request, chunks, settings, key):
    # Caller's owned Document is obtained by the endpoint before this helper.
    rows = db.scalars(select(LearningArtifact).where(
        LearningArtifact.document_id == document.id, LearningArtifact.mode == settings.llm_mode,
        LearningArtifact.artifact_type == request.artifact_type,
        LearningArtifact.validation_status == "accepted", LearningArtifact.context_hash == key)
        .order_by(LearningArtifact.created_at.desc(), LearningArtifact.id)).all()
    for row in rows:
        try:
            quality = row.quality_json
            if (quality.get("source_revision_sha256") != document.sha256
                    or quality.get("validation_status") != "accepted"):
                continue
            candidate = LearningContentCandidate.model_validate(row.candidate_json)
            if isinstance(candidate.payload, FlashcardContent) and not has_distinct_flashcard_answer(candidate.payload.front, candidate.payload.back):
                continue
            if candidate.artifact_type != request.artifact_type or candidate.lineage.mode != settings.llm_mode:
                continue
            refs = [EvidenceReference.model_validate(raw) for raw in quality.get("source_references", [])]
            if not refs or not set(candidate.evidence_ids).issubset({ref.evidence_id for ref in refs}):
                continue
            for ref in refs:
                EvidenceReferenceValidator().validate(ref, chunks, document_id=document.id)
            return row
        except (AICoreError, ValueError, TypeError, KeyError):
            continue
    return None
