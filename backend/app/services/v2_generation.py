"""Stage 3B: fail-closed offline-safe pipeline orchestration, separate from v1.

Only uses source-scoped, versioned prepared knowledge. QA uses local hybrid
retrieval in an explicitly enabled preview.
Worker never publishes a candidate that failed QualityGateV2.
"""
from __future__ import annotations

import logging
import json
from hashlib import sha256
from time import perf_counter
from sqlalchemy import select
from sqlalchemy.orm import Session
from pydantic import SecretStr

from app.core.config import Settings
from app.services.preparation_identity import preparation_embedding_revision
from app.db.models import (AIJobV2, AIGenerationRunV2, Document, DocumentAIState,
                           SourceChunk, EvidenceReferenceV2)
from app.services.retrieval_pg import chunk_from_db
from app.services.context_budget import BUDGET_VERSION, budget_prepared
from app.services.compact_prompt import CompactTaskProvider
from app.services.provider_usage import record_cache_hit
from app.services.v2_preparation import PostgresPreparationRepository
from app.services.v2_jobs import now, update_stage
from app.services.v2_qa import retrieve_qa
from edumind_ai_core.knowledge.extraction import ExtractionPromptBuilder
from edumind_ai_core.v2.contracts import (GenerationInput, GenerationOutput,
                                            PreparationIdentity, V2Evidence, PreparationOutput)
from edumind_ai_core.v2.generation import TaskSpecificGenerator
from edumind_ai_core.v2.provider import TaskProvider, default_profiles
from edumind_ai_core.v2.quality import (ProviderPedagogicalCritic, ProviderSemanticJudge,
                                        ProviderReviser, QualityGateV2, QualityRunner,
                                        public_artifact)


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
    try:
        embedding_revision = preparation_embedding_revision(settings)
    except ValueError:
        raise GenerationFailure("model_revision_missing") from None
    # Settings/model revisions identify the content actually validated in this run.
    if (identity.extraction_model != settings.extraction_model
        or identity.embedding_revision != embedding_revision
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
        AIJobV2.lease_until > now(),
        AIJobV2.cancel_requested.is_(False))
    if lock:
        stmt = stmt.with_for_update()
    job = db.scalar(stmt)
    if job is None:
        raise GenerationFailure("job_cancelled_or_lease_lost")
    return job


def _real_generator(settings: Settings, prepared=None, chunks=()):
    # Task counters are conservative preflight estimates; Responses reports usage.
    # Review/generation models are independently configurable, without fixture fallback.
    profiles = default_profiles(generation_model=settings.learning_llm_model or settings.llm_model,
                                extraction_model=settings.extraction_model,
                                review_model=settings.review_llm_model)
    # The durable worker owns retries; avoid multiplying paid calls inline.
    profiles["qa"] = profiles["qa"].model_copy(update={"max_retries": 0})
    provider = TaskProvider(api_key=SecretStr(settings.openai_api_key), profiles=profiles,
                            base_url=settings.openai_base_url)
    if prepared is not None:
        provider = CompactTaskProvider(provider, prepared, chunks, settings.max_context_tokens)
    counters = {task: provider.counter(task) for task in
                ("qa", "summary", "flashcard", "mindmap", "mcq", "revision")}
    reviser = (ProviderReviser(provider, profiles["revision"], counters["revision"], prepared)
               if prepared is not None else None)
    quality = QualityRunner(QualityGateV2(judge=ProviderSemanticJudge(provider),
                                           critic=ProviderPedagogicalCritic(provider)),
                            reviser=reviser)
    return TaskSpecificGenerator(provider=provider, counters=counters,
                                 profiles=profiles, quality=quality)


QA_ABSTENTION = "Chưa đủ bằng chứng trong tài liệu để trả lời câu hỏi này."


def safe_qa_abstention(output: GenerationOutput) -> bool:
    a, v = output.artifact, output.validation
    return (a.kind == "qa" and a.payload.abstained and not a.claims
            and v.status == "accepted" and v.scores is None and v.dqs is None
            and v.reason_codes == ("insufficient_evidence_abstention",))


def generation_result(request: GenerationInput, outputs: list[GenerationOutput], *,
                      document_hash: str) -> dict:
    """Validate fresh or recovered outputs before calculating the public counters."""
    accepted = reviewed = 0
    for output in outputs:
        GenerationOutput.model_validate(output.model_dump(mode="json"))
        artifact, validation = output.artifact, output.validation
        if (artifact.document_id != request.document_id
            or artifact.source_document_hash != document_hash
            or artifact.kind != request.kind):
            raise GenerationFailure("generated_document_mismatch")
        if validation.artifact_id != artifact.artifact_id:
            raise GenerationFailure("validation_identity_mismatch")
        size = len(artifact.payload.items) if artifact.kind in {"flashcard", "mcq"} else 1
        if safe_qa_abstention(output):
            continue
        if artifact.kind == "qa" and artifact.payload.abstained and validation.status == "accepted":
            raise GenerationFailure("invalid_accepted_quality_report")
        if validation.status == "accepted":
            if (validation.scores is None or validation.dqs is None or validation.dqs < .85
                or validation.scores.grounding < .95 or validation.scores.correctness < .90):
                raise GenerationFailure("invalid_accepted_quality_report")
            accepted += size
        else:
            reviewed += size
    if accepted > request.count:
        raise GenerationFailure("generated_count_mismatch")
    return {**({"abstained": any(safe_qa_abstention(o) for o in outputs)} if request.kind == "qa" else {}),
            "artifact_type": request.kind, "requested": request.count,
            "accepted": accepted, "missing": request.count - accepted,
            "review_required": reviewed, "quality_gate": "v2"}


def generation_context_hash(document, request, prepared, chunks, settings):
    identity = {"document": document.id, "revision": document.sha256,
        "preparation": prepared.identity.cache_key, "request": request.model_dump(mode="json"),
        "units": [(w.unit.knowledge_unit_id, w.content_sha256) for w in prepared.units],
        "chunks": sorted((c.chunk_id, c.content_sha256) for c in chunks),
        "model": settings.learning_llm_model or settings.llm_model,
        "review_model": settings.review_llm_model, "budget": settings.max_context_tokens,
        "adapter": BUDGET_VERSION,
        "prompt_versions": {task: profile.prompt_version for task, profile in default_profiles().items()}}
    return sha256(json.dumps(identity, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def cached_generation(db, document, request, key):
    rows = db.execute(select(AIGenerationRunV2, AIJobV2)
        .join(AIJobV2, AIJobV2.id == AIGenerationRunV2.job_id).where(
            AIJobV2.document_id == document.id, AIJobV2.owner_id == document.owner_id,
            AIJobV2.status == "completed", AIGenerationRunV2.context_hash == key)
        .order_by(AIGenerationRunV2.created_at.desc())).all()
    for run, source_job in rows:
        try:
            outputs = [GenerationOutput.model_validate(raw) for raw in run.artifact_json["outputs"]]
            result = generation_result(request, outputs, document_hash=document.sha256)
            # Failed/partial/abstained candidates are never a generation cache hit.
            if (result["accepted"] == request.count and not result["review_required"]
                    and public_generation(db, source_job).get("accepted") == request.count):
                return run, outputs, result
        except (KeyError, ValueError, TypeError, GenerationFailure):
            continue
    return None


def generate_document(db: Session, document: Document, settings: Settings, *,
                      job_id: str, lease_token: str, expected_sha256: str,
                      generator=None, retriever=None) -> dict:
    """Stage results in the caller's transaction; finish() commits the run and job together."""
    started = perf_counter()
    if not settings.ai_v2_generation_enabled or not settings.ai_v2_queue_enabled:
        raise GenerationFailure("generation_not_enabled")
    if settings.llm_mode != "real_model" or not settings.openai_api_key:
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
    if request.document_id != document.id or request.kind not in {"qa", "summary", "flashcard", "mindmap", "mcq"} or not request.allow_external_processing:
        raise GenerationFailure("unsupported_generation_request")
    if request.kind == "qa" and (not settings.ai_v2_qa_enabled or request.count != 1):
        raise GenerationFailure("qa_not_ready")
    # Recover runs persisted by older workers BEFORE making another paid call.
    existing = db.scalar(select(AIGenerationRunV2).where(AIGenerationRunV2.job_id == job_id))
    if existing is not None:
        state = db.get(DocumentAIState, existing.state_id) if existing.state_id else None
        if (state is None or state.status != "ready" or state.document_id != document.id
            or state.document_hash != expected_sha256):
            raise GenerationFailure("document_revision_changed")
        try:
            outputs = [GenerationOutput.model_validate(raw) for raw in existing.artifact_json["outputs"]]
        except (KeyError, TypeError, ValueError):
            raise GenerationFailure("invalid_persisted_generation") from None
        result = generation_result(request, outputs, document_hash=expected_sha256)
        record_cache_hit(f"v2_{request.kind}")
        verify_generation_job(db, job_id, lease_token, lock=True)
        return result
    state = ready_state(db, document)
    prepared, chunks = load_generation_sources(db, document, state, settings)
    if isinstance(prepared, PreparationOutput) and request.kind != "qa":
        prepared, chunks = budget_prepared(prepared, chunks, request, settings.max_context_tokens)
    cache_key = (generation_context_hash(document, request, prepared, chunks, settings)
                 if isinstance(prepared, PreparationOutput) and request.kind != "qa" else None)
    cached = cached_generation(db, document, request, cache_key) if cache_key else None
    if cached:
        source, outputs, result = cached
        record_cache_hit(f"v2_{request.kind}")
        verify_generation_job(db, job_id, lease_token, lock=True)
        db.add(AIGenerationRunV2(job_id=job_id, state_id=state.id, context_hash=cache_key,
            artifact_json={"outputs": [output.model_dump(mode="json") for output in outputs]},
            validation_json={**source.validation_json, "cache_hit": True,
                "generation_latency_ms": max(0, (perf_counter() - started) * 1000)}, provider_runs_json=[]))
        db.flush()
        return result
    if not update_stage(db, job_id, lease_token, stage="generation_and_quality", progress=40):
        raise GenerationFailure("job_cancelled_or_lease_lost")
    service = generator if generator is not None else _real_generator(settings, prepared=prepared, chunks=chunks)
    trace = getattr(getattr(service, "provider", None), "runs", None)
    trace_start = len(trace) if trace is not None else 0
    context, retrieval_trace = None, None
    if request.kind == "qa":
        if not update_stage(db, job_id, lease_token, stage="hybrid_retrieval", progress=35):
            raise GenerationFailure("job_cancelled_or_lease_lost")
        context, retrieval_trace = retrieve_qa(db, document, request, settings, chunks,
                                               service.counters["qa"], retriever=retriever)
        if not update_stage(db, job_id, lease_token, stage="generation_and_quality", progress=50):
            raise GenerationFailure("job_cancelled_or_lease_lost")
    # In v2 MCQs are split into independently validated questions; do not claim
    # the requested quantity succeeded when fewer are accepted.
    if request.kind == "mcq":
        batch = service.generate_mcq_batch(request, prepared, chunks=chunks,
                                           authorized_document_ids=(document.id,))
        outputs = list(batch.accepted)
        provider_runs = batch.provider_runs
        decisions = getattr(batch, "decisions", ()) or tuple(output.validation for output in outputs)
        # Non-accepted candidates from batch are intentionally not persisted.
    else:
        outputs = [service.generate(request, prepared, chunks=chunks,
                                    **({"context": context} if request.kind == "qa" else {}),
                                    authorized_document_ids=(document.id,))]
        provider_runs = tuple(run for output in outputs for run in output.provider_runs)
        decisions = tuple(output.validation for output in outputs)
    if trace is not None:
        provider_runs = trace[trace_start:]
    result = generation_result(request, outputs, document_hash=expected_sha256)
    verify_generation_job(db, job_id, lease_token, lock=True)
    current = db.scalar(select(Document).where(Document.id == document.id,
                     Document.owner_id == job.owner_id, Document.sha256 == expected_sha256,
                     Document.status == "processed").with_for_update())
    if current is None:
        raise GenerationFailure("document_revision_changed")
    db.add(AIGenerationRunV2(job_id=job_id, state_id=state.id, context_hash=cache_key,
        artifact_json={"outputs": [r.model_dump(mode="json") for r in outputs]},
        validation_json={"statuses": [decision.status for decision in decisions],
                         **({"retrieval": retrieval_trace} if retrieval_trace is not None else {}),
                         "decisions": [decision.model_dump(mode="json") for decision in decisions],
                         "reason_codes": list(dict.fromkeys(code for decision in decisions for code in decision.reason_codes)),
                         "requested": request.count, "accepted": result["accepted"],
                         "generation_latency_ms": max(0, (perf_counter() - started) * 1000),
                         "missing": result["missing"]},
        provider_runs_json=[run.model_dump(mode="json") for run in provider_runs]))
    db.flush()
    logger.info("v2_generation_quality_decision job_id=%s kind=%s accepted=%d review_required=%d missing=%d",
                job_id, request.kind, result["accepted"], result["review_required"], result["missing"])
    return result


QUALITY_MESSAGES = {
    "insufficient_evidence_abstention": QA_ABSTENTION,
    "semantic_review_failed": "Dịch vụ đối chiếu chất lượng chưa hoàn tất kiểm tra.",
    "semantic_review_unavailable": "Chưa có kết quả đối chiếu chất lượng độc lập.",
    "quality_gate_not_configured": "Bộ kiểm định chất lượng chưa được cấu hình đầy đủ.",
    "claim_unsupported": "Có thông tin chưa được bằng chứng trong PDF hỗ trợ.",
    "claim_uncertain": "Bằng chứng chưa đủ rõ để xác nhận nội dung.",
    "grounding_below_threshold": "Mức độ bám sát nguồn chưa đạt yêu cầu.",
    "correctness_below_threshold": "Độ đúng của nội dung chưa đạt yêu cầu.",
    "dqs_below_threshold": "Điểm chất lượng tổng hợp chưa đạt yêu cầu.",
    "duplicate_mcq": "Có câu hỏi trùng lặp.",
    "duplicate_flashcard": "Có thẻ ghi nhớ trùng lặp.",
    "mcq_answer_leakage": "Cấu trúc câu hỏi làm lộ đáp án.",
    "mcq_pedagogical_structure": "Cấu trúc câu hỏi chưa đạt yêu cầu học tập.",
    "flashcard_pedagogical_structure": "Cấu trúc thẻ ghi nhớ chưa phù hợp.",
    "quality_review_required": "Có nội dung cần được kiểm tra thêm trước khi công bố.",
}


def public_quality(validation_json: dict) -> dict:
    # Never expose arbitrary critic text, claims, answer keys or provider output.
    reasons = []
    statuses = validation_json.get("statuses", [])
    has_pending = any(status in {"needs_review", "rejected"} for status in statuses)
    for raw in validation_json.get("reason_codes", []):
        prefix = raw.split(":", 1)[0] if isinstance(raw, str) else ""
        # Accepted reports also contain informational success codes. Do not turn
        # those into warnings that contradict the publication decision.
        if prefix not in QUALITY_MESSAGES and not has_pending:
            continue
        code = prefix if prefix in QUALITY_MESSAGES else "quality_review_required"
        if code not in reasons:
            reasons.append(code)
    return {"needs_review_candidates": statuses.count("needs_review"),
            "rejected_candidates": statuses.count("rejected"),
            "reasons": [{"code": code, "message": QUALITY_MESSAGES[code]} for code in reasons]}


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
    if state is None or state.status != "ready" or state.document_id != doc.id or state.document_hash != doc.sha256:
        return {"status": "stale", "artifacts": [], "accepted": 0}
    public = []
    evidence = {}
    for row in db.scalars(select(EvidenceReferenceV2).where(EvidenceReferenceV2.state_id == state.id)):
        try:
            wrapped = V2Evidence.model_validate(row.payload_json)
            reference = wrapped.reference
            if reference.document_id == doc.id and (doc.page_count is None or reference.page_to <= doc.page_count):
                evidence[reference.evidence_id] = reference
        except (TypeError, ValueError):
            continue
    for raw in run.artifact_json.get("outputs", []):
        try:
            item = GenerationOutput.model_validate(raw)
            v = item.validation
            if ((safe_qa_abstention(item) or (not (item.artifact.kind == "qa" and item.artifact.payload.abstained)
                and v.status == "accepted" and v.scores is not None and v.dqs is not None
                and v.dqs >= .85 and v.scores.grounding >= .95 and v.scores.correctness >= .90
                ))
                and item.artifact.document_id == doc.id
                and item.artifact.source_document_hash == doc.sha256):
                candidate = public_artifact(item.artifact, v)
                if candidate is not None:
                    if item.artifact.kind == "qa" and item.artifact.payload.abstained:
                        candidate["payload"]["answer"] = QA_ABSTENTION
                    if item.artifact.kind != "mcq":
                        pages = sorted({(evidence[eid].page_from, evidence[eid].page_to)
                            for claim in item.artifact.claims for eid in claim.evidence_ids if eid in evidence})
                        candidate["source_pages"] = [{"page_from": start, "page_to": end} for start, end in pages]
                    if item.artifact.kind == "mindmap":
                        claims = {claim.claim_id: claim for claim in item.artifact.claims}
                        for element in (*candidate["payload"]["nodes"], *candidate["payload"]["edges"]):
                            element["evidence_ids"] = sorted({eid for cid in element.get("claim_ids", [])
                                if cid in claims for eid in claims[cid].evidence_ids if eid in evidence})
                    public.append(candidate)
        except (TypeError, ValueError):
            # Failed to re-validate: never leak raw persisted content.
            continue
    accepted_items = sum(len(item.get("items", [])) if item["kind"] == "mcq"
                         else len(item.get("payload", {}).get("items", [])) if item["kind"] == "flashcard"
                         else 0 if item["kind"] == "qa" and item["payload"]["abstained"]
                         else 1 for item in public)
    requested = (run.validation_json or {}).get("requested")
    quantity = {"requested": requested, "missing": max(0, requested - accepted_items)} if type(requested) is int and requested > 0 else {}
    return {"status": "completed", "artifacts": public,
            "abstained": any(item["kind"] == "qa" and item["payload"]["abstained"] for item in public),
            **quantity,
            "accepted": accepted_items, "artifact_count": len(public), "quality_gate": "v2",
            "quality": public_quality(run.validation_json or {})}
