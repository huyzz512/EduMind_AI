"""Stage 3B: fail-closed offline-safe pipeline orchestration, separate from v1.

Only uses source-scoped, versioned prepared knowledge. QA is deliberately not
wired until the local cross-encoder reranker and hybrid search are verified.
Worker never publishes a candidate that failed QualityGateV2.
"""
from __future__ import annotations

import logging
from sqlalchemy import select
from sqlalchemy.orm import Session
from pydantic import SecretStr

from app.core.config import Settings
from app.db.models import (AIJobV2, AIGenerationRunV2, Document, DocumentAIState,
                           SourceChunk)
from app.services.retrieval_pg import chunk_from_db
from app.services.v2_preparation import PostgresPreparationRepository
from edumind_ai_core.knowledge.extraction import ExtractionPromptBuilder
from edumind_ai_core.v2.contracts import (GenerationInput, GenerationOutput,
                                            PreparationIdentity)
from edumind_ai_core.v2.generation import TaskSpecificGenerator
from edumind_ai_core.v2.provider import TaskProvider, default_profiles
from edumind_ai_core.v2.quality import (ProviderPedagogicalCritic, ProviderSemanticJudge,
                                        QualityGateV2, QualityRunner, public_artifact)


logger = logging.getLogger("edumind.v2.generation")


class GenerationFailure(Exception):
    def __init__(self, code: str):
        self.code = code
        super().__init__(code)


def ready_state(db: Session, document: Document) -> DocumentAIState:
    """One document, one current prepared revision; never mix stale identities."""
    state = db.scalar(select(DocumentAIState).where(
        DocumentAIState.document_id == document.id,
        DocumentAIState.document_hash == document.sha256,
        DocumentAIState.status == "ready",
    ).order_by(DocumentAIState.created_at.desc(), DocumentAIState.id.desc()).limit(1))
    if state is None:
        raise GenerationFailure("knowledge_preparation_required")
    return state


def load_generation_sources(db: Session, document: Document, state: DocumentAIState, settings: Settings):
    if state.document_id != document.id or state.document_hash != document.sha256:
        raise GenerationFailure("document_revision_changed")
    try:
        identity = PreparationIdentity.model_validate(state.preparation_json["identity"])
    except (KeyError, TypeError, ValueError):
        raise GenerationFailure("invalid_preparation_identity") from None
    if identity.document_id != document.id or identity.document_hash != document.sha256 or identity.cache_key != state.preparation_key:
        raise GenerationFailure("invalid_preparation_identity")
    # Settings/model revisions identify the content actually validated in this run.
    if (identity.extraction_model != settings.llm_model
        or identity.embedding_revision != settings.bge_model_revision
        or identity.extraction_prompt_version != ExtractionPromptBuilder.version):
        raise GenerationFailure("preparation_model_revision_mismatch")
    rows = db.scalars(select(SourceChunk).join(Document, Document.id == SourceChunk.document_id).where(
        SourceChunk.document_id == document.id, Document.owner_id == document.owner_id,
        Document.sha256 == document.sha256).order_by(SourceChunk.chunk_index, SourceChunk.id).limit(33)).all()
    if not rows or len(rows) > 32:
        raise GenerationFailure("source_chunk_limit_or_missing")
    if len({row.chunker_version for row in rows}) != 1 or identity.chunking_version != rows[0].chunker_version:
        raise GenerationFailure("chunk_revision_mismatch")
    prepared = PostgresPreparationRepository(db, identity).load(identity.cache_key)
    if prepared is None or prepared.status != "ready":
        raise GenerationFailure("knowledge_preparation_required")
    chunks = tuple(chunk_from_db(row) for row in rows)
    used = {chunk.chunk_id for chunk in chunks}
    if any(chunk_id not in used for unit in prepared.units for chunk_id in unit.unit.source_chunk_ids):
        raise GenerationFailure("prepared_knowledge_chunk_mismatch")
    return prepared, chunks


def verify_generation_job(db: Session, job_id: str, lease_token: str, *, lock: bool = False) -> AIJobV2:
    stmt = select(AIJobV2).where(
        AIJobV2.id == job_id, AIJobV2.status == "running",
        AIJobV2.lease_token == lease_token,
        AIJobV2.cancel_requested.is_(False))
    if lock:
        stmt = stmt.with_for_update()
    job = db.scalar(stmt)
    if job is None:
        raise GenerationFailure("job_cancelled_or_lease_lost")
    return job


def _real_generator(settings: Settings):
    # All calls use real model token counting. No fixture fallback and no blind
    # judge: a second Gemini pass independently checks citations and pedagogy.
    profiles = default_profiles(generation_model=settings.llm_model,
                                extraction_model=settings.llm_model)
    provider = TaskProvider(api_key=SecretStr(settings.gemini_api_key), profiles=profiles)
    quality = QualityRunner(QualityGateV2(judge=ProviderSemanticJudge(provider),
                                           critic=ProviderPedagogicalCritic(provider)))
    counters = {task: provider.counter(task) for task in ("summary", "flashcard", "mindmap", "mcq")}
    return TaskSpecificGenerator(provider=provider, counters=counters,
                                 profiles=profiles, quality=quality)


def generate_document(db: Session, document: Document, settings: Settings, *,
                      job_id: str, lease_token: str, expected_sha256: str,
                      generator=None) -> dict:
    """Worker-only. The only public result is validated, accepted output."""
    if not settings.ai_v2_generation_enabled or not settings.ai_v2_queue_enabled:
        raise GenerationFailure("generation_not_enabled")
    if settings.llm_mode != "real_model" or not settings.gemini_api_key:
        raise GenerationFailure("real_model_required")
    if document.sha256 != expected_sha256 or document.status != "processed":
        raise GenerationFailure("document_revision_changed")
    job = verify_generation_job(db, job_id, lease_token)
    if job.document_id != document.id or job.owner_id != document.owner_id:
        raise GenerationFailure("unauthorized_job_scope")
    if job.job_type != "learning_generate" or job.request_json.get("document_sha256") != expected_sha256 or not job.request_json.get("allow_external_processing"):
        raise GenerationFailure("invalid_generation_job")
    try:
        request = GenerationInput.model_validate(job.request_json["generation"])
    except (KeyError, ValueError, TypeError):
        raise GenerationFailure("invalid_generation_request") from None
    if request.document_id != document.id or request.kind not in {"summary", "flashcard", "mindmap", "mcq"} or not request.allow_external_processing:
        raise GenerationFailure("unsupported_generation_request")
    state = ready_state(db, document)
    prepared, chunks = load_generation_sources(db, document, state, settings)
    service = generator if generator is not None else _real_generator(settings)
    # In v2 MCQs are split into independently validated questions; do not claim
    # the requested quantity succeeded when fewer are accepted.
    if request.kind == "mcq":
        batch = service.generate_mcq_batch(request, prepared, chunks=chunks,
                                           authorized_document_ids=(document.id,))
        outputs = list(batch.accepted)
        missing = len(batch.missing_blueprint_ids)
        # Non-accepted candidates from batch are intentionally not persisted.
    else:
        outputs = [service.generate(request, prepared, chunks=chunks,
                                    authorized_document_ids=(document.id,))]
        missing = 0
    for result in outputs:
        if result.artifact.document_id != document.id or result.artifact.source_document_hash != document.sha256:
            raise GenerationFailure("generated_document_mismatch")
        if result.validation.artifact_id != result.artifact.artifact_id:
            raise GenerationFailure("validation_identity_mismatch")
        # A forged/stale acceptance must fail schema and identity checks before saving.
        GenerationOutput.model_validate(result.model_dump(mode="json"))
    for output in outputs:
        if output.validation.status == "accepted":
            v = output.validation
            if (v.scores is None or v.dqs is None or v.dqs < .85
                or v.scores.grounding < .95 or v.scores.correctness < .90):
                raise GenerationFailure("invalid_accepted_quality_report")
    accepted = [result for result in outputs if result.validation.status == "accepted"]
    def size(result):
        payload = result.artifact.payload
        return len(payload.items) if result.artifact.kind in {"flashcard", "mcq"} else 1
    accepted_items = sum(size(result) for result in accepted)
    pending_items = max(0, request.count - accepted_items)
    reviewed_items = sum(size(result) for result in outputs if result.validation.status != "accepted")
    existing = db.scalar(select(AIGenerationRunV2).where(AIGenerationRunV2.job_id == job_id))
    # A worker can lose the lease immediately after an earlier DB commit. Avoid
    # overwriting already persisted results on a later claim/recovery.
    if existing is not None:
        raise GenerationFailure("generation_run_already_exists")
    verify_generation_job(db, job_id, lease_token, lock=True)
    current = db.scalar(select(Document).where(Document.id == document.id,
                     Document.owner_id == job.owner_id, Document.sha256 == expected_sha256))
    if current is None:
        raise GenerationFailure("document_revision_changed")
    db.add(AIGenerationRunV2(job_id=job_id, state_id=state.id,
        artifact_json={"outputs": [r.model_dump(mode="json") for r in outputs]},
        validation_json={"statuses": [r.validation.status for r in outputs],
                         "reason_codes": list(dict.fromkeys(code for r in outputs for code in r.validation.reason_codes)),
                         "requested": request.count, "accepted": accepted_items, "missing": pending_items},
        provider_runs_json=[run.model_dump(mode="json") for output in outputs
                            for run in output.provider_runs]))
    db.commit()
    logger.info("v2_generation_quality_decision job_id=%s kind=%s accepted=%d review_required=%d missing=%d",
                job_id, request.kind, accepted_items, reviewed_items, pending_items)
    return {"artifact_type": request.kind, "requested": request.count,
            "accepted": accepted_items, "missing": pending_items,
            "review_required": reviewed_items, "quality_gate": "v2"}


def public_generation(db: Session, job: AIJobV2) -> dict:
    """No answer key or unapproved payload ever leaves this endpoint."""
    run = db.scalar(select(AIGenerationRunV2).where(AIGenerationRunV2.job_id == job.id))
    if run is None or job.status != "completed":
        return {"status": job.status, "artifacts": [], "accepted": 0}
    # Stale document revisions cannot serve previously accepted output.
    doc = db.scalar(select(Document).where(Document.id == job.document_id,
                       Document.owner_id == job.owner_id,
                       Document.sha256 == job.request_json.get("document_sha256")))
    if doc is None:
        return {"status": "stale", "artifacts": [], "accepted": 0}
    state = db.get(DocumentAIState, run.state_id)
    if state is None or state.document_hash != doc.sha256:
        return {"status": "stale", "artifacts": [], "accepted": 0}
    public = []
    for raw in run.artifact_json.get("outputs", []):
        try:
            item = GenerationOutput.model_validate(raw)
            v = item.validation
            if (v.status == "accepted" and v.scores is not None and v.dqs is not None
                and v.dqs >= .85 and v.scores.grounding >= .95 and v.scores.correctness >= .90
                and item.artifact.document_id == doc.id
                and item.artifact.source_document_hash == doc.sha256):
                candidate = public_artifact(item.artifact, v)
                if candidate is not None:
                    public.append(candidate)
        except (TypeError, ValueError):
            # Failed to re-validate: never leak raw persisted content.
            continue
    accepted_items = sum(len(item.get("items", [])) if item["kind"] == "mcq"
                         else len(item.get("payload", {}).get("items", [])) if item["kind"] == "flashcard"
                         else 1 for item in public)
    return {"status": "completed", "artifacts": public,
            "accepted": accepted_items, "artifact_count": len(public), "quality_gate": "v2"}
