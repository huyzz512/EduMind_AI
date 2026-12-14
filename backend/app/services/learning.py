"""Coordinate Huy's AI pipeline with Dai's DB adapter and access control.

Important: no custom fake summaries or invented citations. Pipeline runs only on
scoped RAG passages, and Quality Gate decides what can be presented.
"""
from collections import Counter
from datetime import datetime, timezone
from hashlib import sha256
import json
import logging
import unicodedata

from fastapi import HTTPException
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from edumind_ai_core.contracts.errors import AICoreError
from edumind_ai_core.contracts.content import FlashcardContent, LearningContentCandidate, MCQContent
from edumind_ai_core.knowledge.extraction import KnowledgeExtractionService, ExtractionPromptBuilder
from edumind_ai_core.generation import SummaryGenerator, FlashcardGenerator, MindmapDataGenerator, MCQGenerator
from edumind_ai_core.quality import QualityGateService
from app.services.context_budget import budget_rag, validated_units
from app.services.artifact_cache import context_cache_key, accepted_context_cache
from app.services.provider_usage import record_cache_hit
from app.services.v2_preparation import PostgresPreparationRepository
from app.db.models import DocumentAIState
from edumind_ai_core.v2.contracts import PreparationIdentity
from app.services.quality_review import build_quality_review, REVIEW_PROMPT_VERSION
from app.services.learning_sources import source_snapshot
from edumind_ai_core.retrieval.service import RetrievalService, SourceAwareRAGService

from app.core.config import Settings
from app.services.preparation_identity import preparation_embedding_revision
from app.db.models import Document, LearningArtifact, SourceChunk
from app.schemas.learning import GenerateLearningRequest, LearningArtifactResponse
from app.services.embedding_provider import get_embedding_service
from app.services.llm_provider import get_llm_provider
from app.services.flashcard_admission import require_distinct_flashcard_answer
from app.services.mcq_objectives import select_mcq_objective, MCQ_OBJECTIVE_VERSION
from app.services.retrieval_pg import PGVectorStore, chunk_from_db
from edumind_ai_core.contracts.retrieval import VectorRecord
from edumind_ai_core.bkt.engine import BKTService
from edumind_ai_core.contracts.learning import BKTObservation, BKTParameters
from app.db.models.quiz import LearnerMastery
from app.services.concept_identity import normalize_concept_ids

BKT_PARAMS = BKTParameters()


def lock_mastery_concepts(db: Session, learner_id: str, concepts) -> None:
    """Shared V1/V2 lock order, including concepts whose first row does not exist."""
    concepts = tuple(concepts)
    if not concepts:
        return
    normalized = normalize_concept_ids(concepts)
    if db.bind is not None and db.bind.dialect.name == "postgresql":
        for concept_id in sorted(normalized):
            db.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(:lock_key, 0))"),
                       {"lock_key": f"edumind:bkt:{learner_id}:{concept_id}"})


def record_bkt_observation(db: Session, *, learner_id: str, question_id: str,
                           concept_ids: tuple[str, ...], observation_id: str,
                           is_correct: bool, observed_at=None):
    """Stage one primary-concept update; caller commits its idempotency record atomically.

    Caller must acquire ALL concept locks in sorted order before the first observation.
    The AI Core engine and its parameter/category policy are used unchanged.
    """
    now = observed_at or datetime.now(timezone.utc)
    concept_ids = normalize_concept_ids(concept_ids)
    primary = concept_ids[0]
    state = db.scalar(select(LearnerMastery).where(
        LearnerMastery.learner_id == learner_id, LearnerMastery.concept_id == primary)
        .execution_options(populate_existing=True))
    observation = BKTObservation(observation_id=observation_id, learner_id=learner_id,
        question_id=question_id, primary_concept_id=primary, concept_ids=concept_ids,
        is_correct=is_correct, observed_at=now, parameters=BKT_PARAMS)
    result = BKTService().update(observation, prior_mastery=state.mastery if state else None)
    if state is None:
        state = LearnerMastery(learner_id=learner_id, concept_id=primary)
        db.add(state)
    state.mastery = result.mastery_next
    state.parameter_version = result.parameter_version
    state.updated_at = now
    db.flush()
    return result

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
    decision = row.quality_json if isinstance(row.quality_json, dict) else {}
    candidate = row.candidate_json if isinstance(row.candidate_json, dict) else {}
    components = decision.get("component_scores")
    components = components if isinstance(components, dict) else {}
    allowed = ("grounding", "completeness", "consistency", "coverage", "uniqueness", "format_validity")
    safe_scores = {
        key: (float(components[key]) if type(components.get(key)) in (int, float) else None)
        for key in allowed
    }
    # Do not give users rejected or pending text as approved content.
    return LearningArtifactResponse(
        id=row.id, document_id=row.document_id, artifact_type=row.artifact_type,
        status=row.validation_status, mode=row.mode, topic=row.topic, query=row.query,
        created_at=row.created_at, dqs=decision.get("dqs"),
        quality_components=safe_scores,
        warnings=list(decision.get("warnings") or []),
        rejection_reasons=list(decision.get("rejection_reasons") or []),
        payload=(candidate.get("payload")
            if row.validation_status == "accepted" and row.artifact_type != "mcq" else None),
        # Correct MCQ option and explanation remain private until quiz submission.
        evidence_ids=list(decision.get("evidence_ids") or []),
        generation_scope=decision.get("generation_scope"),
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


def stored_candidates(
    db: Session, *, document_id: str, artifact_type: str, mode: str,
) -> tuple[LearningContentCandidate, ...]:
    """Return every schema-valid prior candidate as generation avoidance context.

    Accepted rows prevent duplicates in the Quality Gate. Review/rejected rows are
    also useful to the model: asking it not to repeat them avoids wasting another
    paid attempt on content that already failed validation.
    """
    rows = db.scalars(select(LearningArtifact).where(
        LearningArtifact.document_id == document_id,
        LearningArtifact.artifact_type == artifact_type,
        LearningArtifact.mode == mode,
    ).order_by(LearningArtifact.created_at, LearningArtifact.id)).all()
    candidates = []
    for row in rows:
        try:
            candidate = LearningContentCandidate.model_validate(row.candidate_json)
        except (TypeError, ValueError):
            continue
        if candidate.artifact_type == artifact_type:
            candidates.append(candidate)
    return tuple(candidates)


def _normalized(value: str) -> str:
    return " ".join(unicodedata.normalize("NFC", value).casefold().split())


def _candidate_identity(candidate: LearningContentCandidate) -> str:
    """Stable content identity independent of IDs invented by the provider."""
    payload = candidate.payload
    if isinstance(payload, MCQContent):
        correct = next(option.text for option in payload.options
                       if option.option_id == payload.correct_option_id)
        identity = {
            "kind": "mcq",
            "question": _normalized(payload.question_text),
            "correct_answer": _normalized(correct),
            "options": sorted(_normalized(option.text) for option in payload.options),
            "explanation": _normalized(payload.explanation),
            "concept_ids": sorted(payload.concept_ids),
            "evidence_ids": sorted(payload.evidence_ids),
        }
    else:
        identity = payload.model_dump(mode="json")
        if isinstance(payload, FlashcardContent):
            identity.pop("flashcard_id", None)
        identity = {
            "kind": candidate.artifact_type,
            "payload": identity,
            "knowledge_unit_ids": sorted(candidate.knowledge_unit_ids),
        }
    encoded = json.dumps(identity, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return sha256(encoded.encode("utf-8")).hexdigest()


def canonicalize_candidate_identity(candidate: LearningContentCandidate) -> LearningContentCandidate:
    """Replace collision-prone provider IDs with a deterministic content ID."""
    content_id = f"{candidate.artifact_type}-{_candidate_identity(candidate)[:32]}"
    payload = candidate.payload
    if isinstance(payload, MCQContent):
        payload = payload.model_copy(update={"question_id": content_id})
    elif isinstance(payload, FlashcardContent):
        payload = payload.model_copy(update={"flashcard_id": content_id})
    return candidate.model_copy(update={"artifact_id": content_id, "payload": payload})


def _ensure_document_indexed(db: Session, document: Document, embedding, metadata, store: PGVectorStore) -> None:
    """Index a processed PDF on demand before a learning request uses RAG."""
    rows = list(db.scalars(select(SourceChunk).where(
        SourceChunk.document_id == document.id,
    ).order_by(SourceChunk.chunk_index)))
    if not rows:
        raise HTTPException(status_code=409, detail="Document has no source chunks")

    chunk_ids = [row.id for row in rows]
    count = store.count_existing(chunk_ids)
    if count == len(rows):
        return
    if count:
        raise HTTPException(status_code=409, detail="Partial index exists; manual repair required")

    try:
        records = [VectorRecord(chunk=chunk_from_db(row)) for row in rows]
        vectors = embedding.embed_batch([record.chunk.text for record in records])
        store.add_embeddings(records, vectors, metadata)
        db.commit()
    except (ValueError, IntegrityError) as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="Embedding indexing rejected due to data or model mismatch") from exc
    except (RuntimeError, OSError) as exc:
        db.rollback()
        raise HTTPException(status_code=503, detail="Embedding model is temporarily unavailable") from exc
    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(status_code=503, detail="Unable to save vectors") from None


def prepared_knowledge(db, document, chunks, settings):
    states = db.scalars(select(DocumentAIState).where(
        DocumentAIState.document_id == document.id, DocumentAIState.document_hash == document.sha256,
        DocumentAIState.status == "ready").order_by(DocumentAIState.created_at.desc())).all()
    allowed = {chunk.chunk_id for chunk in chunks}
    for state in states:
        try:
            identity = PreparationIdentity.model_validate(state.preparation_json["identity"])
            if (identity.document_id != document.id or identity.document_hash != document.sha256
                    or identity.extraction_model != settings.extraction_model
                    or identity.embedding_revision != preparation_embedding_revision(settings)
                    or identity.extraction_prompt_version != ExtractionPromptBuilder.version
                    or any(chunk.chunker_version != identity.chunking_version for chunk in chunks)
                    or identity.cache_key != state.preparation_key):
                continue
            prepared = PostgresPreparationRepository(db, identity).load(identity.cache_key)
            units = tuple(w.unit for w in prepared.units if w.unit.mode == settings.llm_mode
                          and set(w.unit.source_chunk_ids).issubset(allowed))
            refs = tuple(w.reference for w in prepared.evidence if w.reference.source_chunk_id in allowed)
            units = validated_units(units, refs, chunks)
            if units:
                needed = {eid for unit in units for eid in unit.evidence_ids}
                return units, tuple(ref for ref in refs if ref.evidence_id in needed)
        except (AICoreError, KeyError, ValueError, TypeError):
            continue
    return None


def run_generation(db: Session, document: Document, request: GenerateLearningRequest, settings: Settings) -> LearningArtifactResponse:
    # Cache hits must obey the same execution-mode policy as fresh providers.
    if settings.environment == "production" and settings.llm_mode == "fixture_test":
        raise HTTPException(status_code=503, detail="Fixture LLM cannot run in production")
    # Document ownership alone does not grant consent to transmit PDF text externally.
    if settings.llm_mode == "real_model" and not request.allow_external_processing:
        raise HTTPException(status_code=403, detail="Explicit consent required for external LLM processing")
    # External providers are never selected silently; test provider is test-labelled.
    embedding = get_embedding_service(settings)
    metadata = embedding.get_model_metadata()
    store = PGVectorStore(db, metadata, test_mode=settings.environment == "test")
    _ensure_document_indexed(db, document, embedding, metadata, store)
    rag = SourceAwareRAGService(RetrievalService(embedding, store))
    try:
        # Retrieval adapter also enforces the document restriction at SQL level.
        context = rag.retrieve(
            request.query, allowed_document_ids=[document.id], document_ids=[document.id],
            top_k=request.top_k, token_budget=min(request.token_budget, settings.max_context_tokens),
        )
        context = budget_rag(context, settings.max_context_tokens)
        if context.status != "ready":
            raise HTTPException(status_code=409, detail="No indexed RAG context: index this PDF in Step 7")
        chunks = tuple(hit.chunk for hit in context.passages)
        source_context_hash, cache_key = context_cache_key(document, request, chunks, settings)
        # MCQ cache lookup follows objective selection, so a new source objective
        # is not mistaken for a previously generated question on the same chunk.
        scoped_mcq = request.artifact_type == "mcq" and settings.llm_mode == "real_model"
        if not scoped_mcq:
            cached = accepted_context_cache(db, document, request, chunks, settings, cache_key)
            if cached is not None:
                record_cache_hit(f"content_generate:{request.artifact_type}")
                return to_public_response(cached)
        llm = get_llm_provider(settings)
        review_model = settings.review_llm_model or settings.learning_llm_model or settings.llm_model
        prepared = prepared_knowledge(db, document, chunks, settings)
        extracted = None
        if prepared:
            valid_units, evidence = prepared
        else:
            # First extraction uses validated immutable sources. Chunks do not
            # have an artifact Quality Gate status; all generated content still does.
            extracted = KnowledgeExtractionService(llm).extract(
                chunks, permission_status={document.id: "permitted"}, topic=request.topic)
            valid_units = validated_units(extracted.units, extracted.evidence, chunks)
            evidence_ids = {eid for unit in valid_units for eid in unit.evidence_ids}
            evidence = tuple(ref for ref in extracted.evidence if ref.evidence_id in evidence_ids)
        if not valid_units:
            # Diagnostic metadata only: never log private PDF snippets or model output.
            logger.warning(
                "knowledge_extraction_no_valid_units document_id=%s unit_statuses=%s issue_codes=%s prompt_version=%s",
                document.id,
                dict(Counter(unit.validation_status for unit in extracted.units) if extracted else {}),
                sorted({issue.code for issue in extracted.issues}) if extracted else [],
                extracted.units[0].prompt_version if extracted and extracted.units else "none",
            )
            raise HTTPException(status_code=409, detail="No validated knowledge extracted from selected sources")
        prior_candidates = stored_candidates(
            db, document_id=document.id, artifact_type=request.artifact_type,
            mode=settings.llm_mode,
        )
        generation_scope = None
        if scoped_mcq:
            valid_units, evidence, generation_scope = select_mcq_objective(
                valid_units, evidence, chunks, prior_candidates, request.variation_index)
            source_context_hash, cache_key = context_cache_key(document, request, chunks, settings,
                objective_id=generation_scope["knowledge_unit_id"])
            cached = accepted_context_cache(db, document, request, chunks, settings, cache_key)
            if cached is not None:
                record_cache_hit("content_generate:mcq")
                return to_public_response(cached)
        generation_metadata = ({"generation_scope": generation_scope, "generation_policy": MCQ_OBJECTIVE_VERSION}
                               if generation_scope else {})
        generated = GENERATOR_BY_TYPE[request.artifact_type](llm).generate(
            valid_units,
            context,
            evidence=evidence,
            existing_candidates=prior_candidates,
            generation_goal=f"{request.topic}: {request.query}",
            variation_index=request.variation_index,
        )
        if isinstance(generated.candidate.payload, FlashcardContent):
            require_distinct_flashcard_answer(generated.candidate.payload.front, generated.candidate.payload.back)
        candidate = canonicalize_candidate_identity(generated.candidate)
        # Content identity, not a collision-prone provider-supplied ID, makes an
        # exact retry idempotent while allowing genuinely different output through.
        previous = db.scalar(select(LearningArtifact).where(
            LearningArtifact.document_id == document.id,
            LearningArtifact.candidate_id == candidate.artifact_id,
            LearningArtifact.mode == generated.mode,
        ))
        if previous is not None:
            # Cached accepted content is final for this generation identity.
            # A needs_review candidate generated before semantic review was
            # enabled may be re-evaluated, but only after explicit consent.
            old_quality = previous.quality_json if isinstance(previous.quality_json, dict) else {}
            review_enabled = (
                settings.quality_semantic_review_enabled
                and settings.llm_mode == "real_model"
                and request.allow_external_processing
            )
            already_reviewed = (old_quality.get("semantic_review_method") == REVIEW_PROMPT_VERSION
                                and old_quality.get("semantic_review_model") == review_model)
            if previous.validation_status == "accepted" or not review_enabled or already_reviewed:
                logger.warning(
                    "learning_cached_return document_id=%s kind=%s status=%s "
                    "review_enabled=%s already_reviewed=%s",
                    document.id, request.artifact_type, previous.validation_status,
                    review_enabled, already_reviewed,
                )
                return to_public_response(previous)
        existing_peers = accepted_peer_candidates(
            db, document_id=document.id, artifact_type=request.artifact_type,
            mode=generated.mode,
        )
        # Gate is authoritative: never assign 'accepted' in API code.
        # The optional semantic reviewer only runs after evidence hard gates and
        # with explicit consent; no fallback invents a passing score.
        reviewers = None
        if (settings.quality_semantic_review_enabled
                and settings.llm_mode == "real_model" and request.allow_external_processing):
            reviewers = build_quality_review(
                llm, candidate, knowledge_units=valid_units,
                evidence=evidence, chunks=chunks,
            )
        gate = (QualityGateService(grounding=reviewers[0], consistency=reviewers[1])
                if reviewers is not None else QualityGateService())
        report = gate.evaluate_set(
            [candidate], knowledge_units=valid_units, evidence=evidence, chunks=chunks,
            reference_concept_ids=sorted({unit.concept_id for unit in valid_units}),
            coverage_scope_id=(f"document:{document.id}:unit:{generation_scope['knowledge_unit_id']}"
                               if generation_scope else f"document:{document.id}"),
            existing_peers=existing_peers,
        )
        decision = report.results[0]
        missing_scores = sorted(
            key for key, value in decision.component_scores.model_dump().items()
            if value is None
        )
        # Use WARNING for needs_review so this is visible in the current Docker
        # logger even when INFO records from the module are filtered.
        log_fn = logger.warning if decision.validation_status != "accepted" else logger.info
        log_fn(
            "learning_quality_decision document_id=%s artifact_type=%s status=%s dqs=%s missing_scores=%s reasons=%s warnings=%s semantic_review=%s",
            document.id, request.artifact_type, decision.validation_status,
            decision.dqs, missing_scores, list(decision.rejection_reasons),
            list(decision.warnings), "completed" if reviewers else "not_evaluated",
        )
        if previous is not None:
            if reviewers is None:
                # No successful semantic evaluation: do not mutate an old audit
                # decision, and do not mislabel it as newly accepted.
                logger.warning(
                    "learning_cached_reassessment_unavailable document_id=%s "
                    "kind=%s old_status=%s missing_scores=%s",
                    document.id, request.artifact_type, previous.validation_status,
                    missing_scores,
                )
                return to_public_response(previous)
            old_quality = previous.quality_json if isinstance(previous.quality_json, dict) else {}
            old_status = previous.validation_status
            prior_history = old_quality.get("quality_review_history")
            if not isinstance(prior_history, list):
                prior_history = []
            # Short, redacted audit trail; no source text or model output.
            previous.context_hash = cache_key
            previous.quality_json = {
                "source_context_hash": source_context_hash,
                **generation_metadata,
                **decision.model_dump(mode="json"),
                **source_snapshot(document, evidence, decision.evidence_ids),
                "semantic_review_method": REVIEW_PROMPT_VERSION,
                "semantic_review_model": review_model,
                "quality_review_history": (prior_history[-3:] + [{
                    "old_status": old_status,
                    "old_dqs": old_quality.get("dqs"),
                    "old_method": old_quality.get("semantic_review_method", "not_evaluated"),
                    "new_status": decision.validation_status,
                    "new_dqs": decision.dqs,
                }]),
            }
            previous.validation_status = decision.validation_status
            # Keep saved candidate evidence references aligned with this gate.
            previous.candidate_json = candidate.model_dump(mode="json")
            db.add(previous)
            db.commit()
            db.refresh(previous)
            logger.warning(
                "learning_cached_reassessment_completed document_id=%s kind=%s "
                "old_status=%s new_status=%s dqs=%s",
                document.id, request.artifact_type, old_status,
                decision.validation_status, decision.dqs,
            )
            return to_public_response(previous)
        row = LearningArtifact(
            document_id=document.id, candidate_id=candidate.artifact_id,
            artifact_type=request.artifact_type, mode=generated.mode,
            validation_status=decision.validation_status, topic=request.topic,
            query=request.query, context_hash=cache_key, candidate_json=candidate.model_dump(mode="json"),
            quality_json={
                "source_context_hash": source_context_hash,
                **generation_metadata,
                **decision.model_dump(mode="json"),
                **source_snapshot(document, evidence, decision.evidence_ids),
                "semantic_review_method": (
                    REVIEW_PROMPT_VERSION if reviewers else "not_evaluated"
                ),
                "semantic_review_model": review_model if reviewers else None,
            },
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
