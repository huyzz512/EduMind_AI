"""V2 preview queue APIs; NEVER serve unverified/generated content."""
from typing import Annotated, Literal
import re
from fastapi import APIRouter, Depends, Header, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from app.api.dependencies import get_current_user
from app.core.config import Settings, get_settings
from app.db.models import AIJobV2, Document, DocumentAIState, KnowledgeUnitV2, EvidenceReferenceV2, User
from app.db.session import get_db
from app.services.v2_jobs import JobLimitExceeded, enqueue, manual_retry, owned_job, request_cancel
from app.services.v2_wakeup import publish_wakeup
from app.services.v2_generation import ready_state, public_generation, GenerationFailure
from app.services.v2_quiz import quiz_result, submit_quiz, QuizV2Error
from app.services.v2_qa import qa_configuration_ready
from app.workers.health import worker_active
from edumind_ai_core.v2.contracts import GenerationInput, GenerationScope

router = APIRouter(prefix="/pipeline-v2", tags=["AI Pipeline v2 (preview queue)"])

class JobSubmit(BaseModel):
    model_config = ConfigDict(extra="forbid")
    job_type: Literal["document_preflight", "knowledge_prepare", "learning_generate"]
    allow_external_processing: bool = False
    generation_kind: Literal["qa", "summary", "flashcard", "mindmap", "mcq"] | None = None
    question: str | None = Field(default=None, min_length=2, max_length=1000)
    count: int = Field(default=1, ge=1, le=10, strict=True)


def public_job(job: AIJobV2) -> dict:
    # No prompts, evidence, provider outputs or unaccepted artifacts in response.
    return {"id": job.id, "document_id": job.document_id, "job_type": job.job_type,
            "status": job.status, "stage": job.current_stage,
            "progress_percent": job.progress_percent, "attempts": job.attempts,
            "retry_count": job.retry_count, "cancel_requested": job.cancel_requested,
            "error": job.error_json if job.status == "failed" else None,
            "result": job.result_json if job.status == "completed" else None}


def queue_enabled(settings: Settings) -> None:
    if not settings.ai_v2_queue_enabled:
        raise HTTPException(status_code=503, detail="V2 job preview is not enabled")


def owned_document(db: Session, user: User, document_id: str) -> Document:
    doc = db.scalar(select(Document).where(Document.id == document_id, Document.owner_id == user.id))
    if doc is None:
        raise HTTPException(status_code=404, detail="Document not found")
    return doc

@router.get("/status")
def pipeline_v2_status(settings: Annotated[Settings, Depends(get_settings)]) -> dict:
    return {"available": False, "feature_flag_enabled": settings.ai_pipeline_v2_enabled,
            "queue_preview_enabled": settings.ai_v2_queue_enabled,
            "state": "generation_preview", "serving": "v1",
            "preparation_enabled": settings.ai_v2_preparation_enabled,
            "generation_enabled": settings.ai_v2_generation_enabled,
            "qa_preview_enabled": settings.ai_v2_qa_enabled,
            "reranker_configured": qa_configuration_ready(settings),
            "missing": (["hybrid_reranker_for_qa"] if not qa_configuration_ready(settings) else []) + ["gold_benchmark", "release_approval"]}

@router.get("/documents/{document_id}/status")
def document_pipeline_v2_status(document_id: str,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)]) -> dict:
    doc = owned_document(db, user, document_id)
    return {"document_id": doc.id, "document_hash": doc.sha256,
            "worker_online": worker_active(db, "v2"),
            "qa_worker_online": worker_active(db, "v2_qa"),
            "qa_preview_enabled": settings.ai_v2_qa_enabled,
            "reranker_configured": qa_configuration_ready(settings),
            "feature_flag_enabled": settings.ai_pipeline_v2_enabled,
            "queue_preview_enabled": settings.ai_v2_queue_enabled,
            "preparation_enabled": settings.ai_v2_preparation_enabled,
            "generation_enabled": settings.ai_v2_generation_enabled,
            "state": "generation_preview", "serving": "v1"}

@router.post("/documents/{document_id}/jobs", status_code=202)
def submit_job(document_id: str, data: JobSubmit,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None) -> dict:
    queue_enabled(settings)
    doc = owned_document(db, user, document_id)
    if doc.status not in {"processed", "needs_ocr"}:
        raise HTTPException(status_code=409, detail="Document must be processed before v2 preflight")
    generation_request = None
    if data.job_type == "learning_generate":
        if doc.status != "processed":
            raise HTTPException(status_code=409, detail="Document must be processed")
        if not settings.ai_v2_generation_enabled:
            raise HTTPException(status_code=503, detail="V2 generation preview is disabled")
        if settings.llm_mode != "real_model" or not settings.openai_api_key:
            raise HTTPException(status_code=503, detail="Real-model OpenAI is required")
        if not data.allow_external_processing:
            raise HTTPException(status_code=403, detail="Explicit consent required")
        if data.generation_kind is None:
            raise HTTPException(status_code=422, detail="generation_kind is required")
        if data.generation_kind == "qa":
            if not data.question or len(data.question.strip()) < 2:
                raise HTTPException(status_code=422, detail="A question is required for QA")
            if not qa_configuration_ready(settings) or not worker_active(db, "v2_qa"):
                raise HTTPException(status_code=503, detail="QA preview models are not ready")
        elif data.question is not None:
            raise HTTPException(status_code=422, detail="question is only valid for QA")
        if (data.generation_kind in {"qa", "summary", "mindmap"} and data.count != 1 or
            data.generation_kind == "flashcard" and not 1 <= data.count <= 10 or
            data.generation_kind == "mcq" and not 1 <= data.count <= 5):
            raise HTTPException(status_code=422, detail="Invalid artifact count")
        try:
            ready_state(db, doc)
        except GenerationFailure:
            raise HTTPException(status_code=409, detail="Prepare validated knowledge before generation") from None
        prompts = {"summary": "Tóm tắt kiến thức có bằng chứng của tài liệu.",
                   "flashcard": "Tạo thẻ ghi nhớ dựa trên kiến thức đã kiểm định.",
                   "mindmap": "Tạo sơ đồ chỉ có quan hệ rõ ràng trong tài liệu.",
                   "mcq": "Tạo câu hỏi trắc nghiệm dựa trên kiến thức đã kiểm định."}
        generation_request = GenerationInput(document_id=doc.id, kind=data.generation_kind,
            scope=GenerationScope(kind="document"), query=data.question.strip() if data.generation_kind == "qa" else prompts[data.generation_kind],
            count=data.count, allow_external_processing=True).model_dump(mode="json")
    elif data.generation_kind is not None or data.question is not None or data.count != 1:
        raise HTTPException(status_code=422, detail="Generation fields are only valid for learning_generate")
    if data.job_type == "knowledge_prepare":
        if doc.status != "processed":
            raise HTTPException(status_code=409, detail="Document must be processed before v2 knowledge preparation")
        if not settings.ai_v2_preparation_enabled:
            raise HTTPException(status_code=503, detail="V2 knowledge preparation is disabled")
        if settings.llm_mode != "real_model" or not settings.openai_api_key:
            raise HTTPException(status_code=503, detail="Real-model OpenAI is required")
        if not data.allow_external_processing:
            raise HTTPException(status_code=403, detail="Explicit consent required for external AI processing")
    elif data.job_type == "document_preflight" and data.allow_external_processing:
        raise HTTPException(status_code=422, detail="External processing is not applicable to preflight")
    if not idempotency_key or not re.fullmatch(r"[A-Za-z0-9._-]{12,128}", idempotency_key):
        raise HTTPException(status_code=422, detail="Idempotency-Key must be 12-128 ASCII characters")
    try:
        job, created = enqueue(db, doc, owner_id=user.id,
                               kind=data.job_type, idempotency_key=idempotency_key,
                               allow_external_processing=data.allow_external_processing,
                               generation_request=generation_request,
                               max_active_jobs=settings.ai_v2_max_active_jobs,
                               daily_paid_job_limit=settings.ai_v2_daily_paid_job_limit)
    except JobLimitExceeded:
        raise HTTPException(status_code=429, detail="V2 job limit reached; try again later",
                            headers={"Retry-After": "60"}) from None
    except ValueError:
        raise HTTPException(status_code=409, detail="Idempotency key conflict") from None
    if created:
        publish_wakeup(settings.ai_v2_redis_url)
    return {**public_job(job), "created": created}

@router.get("/documents/{document_id}/jobs")
def list_document_jobs(document_id: str,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)]) -> list[dict]:
    owned_document(db, user, document_id)
    rows = db.scalars(select(AIJobV2).where(
        AIJobV2.document_id == document_id, AIJobV2.owner_id == user.id,
    ).order_by(AIJobV2.created_at.desc(), AIJobV2.id.desc()).limit(25)).all()
    return [public_job(job) for job in rows]

@router.get("/jobs/{job_id}")
def get_job(job_id: str,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)]) -> dict:
    job = owned_job(db, user.id, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")
    return public_job(job)

@router.post("/jobs/{job_id}/cancel")
def cancel_job(job_id: str,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)]) -> dict:
    queue_enabled(settings)
    job = owned_job(db, user.id, job_id, lock=True)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")
    return public_job(request_cancel(db, job))

@router.post("/jobs/{job_id}/retry")
def retry_job(job_id: str,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)]) -> dict:
    queue_enabled(settings)
    job = owned_job(db, user.id, job_id, lock=True)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")
    try:
        job = manual_retry(db, job)
    except ValueError:
        raise HTTPException(status_code=409, detail="Job not eligible for retry") from None
    publish_wakeup(settings.ai_v2_redis_url)
    return public_job(job)


@router.get("/jobs/{job_id}/artifacts")
def job_artifacts(job_id: str,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)]) -> dict:
    if not settings.ai_v2_generation_enabled:
        raise HTTPException(status_code=503, detail="V2 generation preview is disabled")
    job = owned_job(db, user.id, job_id)
    if job is None or job.job_type != "learning_generate":
        raise HTTPException(status_code=404, detail="Generation job not found")
    # This is preview-only, never routes to the v1 student learning UI.
    return public_generation(db, job)

@router.get("/documents/{document_id}/preparations")
def list_preparations(document_id: str,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)]) -> list[dict]:
    owned_document(db, user, document_id)
    states = db.scalars(select(DocumentAIState).where(
        DocumentAIState.document_id == document_id,
    ).order_by(DocumentAIState.created_at.desc()).limit(10)).all()
    ids = [state.id for state in states]
    unit_counts = dict(db.execute(select(KnowledgeUnitV2.state_id, func.count())
        .where(KnowledgeUnitV2.state_id.in_(ids)).group_by(KnowledgeUnitV2.state_id)).all()) if ids else {}
    evidence_counts = dict(db.execute(select(EvidenceReferenceV2.state_id, func.count())
        .where(EvidenceReferenceV2.state_id.in_(ids)).group_by(EvidenceReferenceV2.state_id)).all()) if ids else {}
    result = []
    for state in states:
        # No PDF quotations, prompts or unreviewed knowledge in this API.
        result.append({"id": state.id, "status": state.status,
                       "pipeline_version": state.pipeline_version,
                       "document_hash": state.document_hash,
                       "unit_count": unit_counts.get(state.id, 0),
                       "evidence_count": evidence_counts.get(state.id, 0)})
    return result


class QuizAnswerV2(BaseModel):
    model_config = ConfigDict(extra="forbid")
    item_id: str = Field(min_length=1, max_length=128)
    selected_option_id: str = Field(min_length=1, max_length=128)

class QuizSubmitV2(BaseModel):
    model_config = ConfigDict(extra="forbid")
    answers: list[QuizAnswerV2] = Field(min_length=1, max_length=10)

@router.post("/jobs/{job_id}/quiz/submit")
def submit_v2_quiz(job_id: str, data: QuizSubmitV2,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)]) -> dict:
    if not settings.ai_v2_generation_enabled:
        raise HTTPException(status_code=503, detail="V2 generation preview is disabled")
    job = owned_job(db, user.id, job_id)
    if job is None or job.job_type != "learning_generate":
        raise HTTPException(status_code=404, detail="Generation job not found")
    try:
        return submit_quiz(db, job, [a.model_dump() for a in data.answers])
    except QuizV2Error as error:
        raise HTTPException(status_code=409 if str(error) != 'invalid_option' else 422,
                            detail=str(error)) from None

@router.get("/jobs/{job_id}/quiz/result")
def get_v2_quiz_result(job_id: str,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)]) -> dict:
    if not settings.ai_v2_generation_enabled:
        raise HTTPException(status_code=503, detail="V2 generation preview is disabled")
    job = owned_job(db, user.id, job_id)
    if job is None or job.job_type != "learning_generate":
        raise HTTPException(status_code=404, detail="Generation job not found")
    try:
        result = quiz_result(db, job)
    except QuizV2Error as error:
        raise HTTPException(status_code=409, detail=str(error)) from None
    if result is None:
        raise HTTPException(status_code=404, detail="Quiz has not been submitted")
    return result
