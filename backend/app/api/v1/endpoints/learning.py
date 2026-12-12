"""JWT-protected learning artifact endpoints. Every read and write is owner-scoped."""
from typing import Annotated
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user
from app.core.config import Settings, get_settings
from app.db.models import Document, LearningArtifact, SourceChunk, User
from app.db.session import get_db
from app.schemas.learning import GenerateLearningRequest, LearningArtifactResponse
from app.services.learning import owned_processed_document, run_generation, to_public_response
from app.services.provider_usage import request_usage_scope
from app.services.learning_sources import artifact_sources
from app.services.document_topics import source_topics
from app.services.mindmap_overview import document_overview
from app.schemas.content_review import ReviewProposal, TargetType
from app.services.content_review import resolve_target, review_history, propose

router = APIRouter(prefix="/learning", tags=["Learning Content / Quality Gate"])


@router.get("/documents/{document_id}/reviews")
def content_history(document_id: str, target_type: TargetType, target_id: str,
    user: Annotated[User, Depends(get_current_user)], db: Annotated[Session, Depends(get_db)]) -> dict:
    document, artifact = resolve_target(db, user.id, document_id, target_type, target_id)
    return review_history(db, document, artifact)


@router.post("/documents/{document_id}/reviews", status_code=201)
def report_content(document_id: str, data: ReviewProposal,
    user: Annotated[User, Depends(get_current_user)], db: Annotated[Session, Depends(get_db)]) -> dict:
    return propose(db, user.id, document_id, data)


@router.get("/documents/{document_id}/topic-suggestions")
def topic_suggestions(document_id: str, user: Annotated[User, Depends(get_current_user)],
                      db: Annotated[Session, Depends(get_db)]) -> dict:
    document = owned_processed_document(db, user.id, document_id)
    chunks = db.scalars(select(SourceChunk).where(SourceChunk.document_id == document.id)
        .order_by(SourceChunk.chunk_index).limit(500)).all()
    topics = db.scalars(select(LearningArtifact.topic).where(LearningArtifact.document_id == document.id,
        LearningArtifact.validation_status == "accepted").order_by(LearningArtifact.created_at.desc()).limit(30)).all()
    return {"topics": [item["label"] for item in source_topics(document.original_filename, chunks, topics)]}


@router.get("/documents/{document_id}/mindmap-overview")
def mindmap_overview(document_id: str, user: Annotated[User, Depends(get_current_user)],
                     db: Annotated[Session, Depends(get_db)]) -> dict:
    document = db.scalar(select(Document).where(Document.id == document_id, Document.owner_id == user.id))
    if document is None:
        raise HTTPException(404, "Document not found")
    return document_overview(db, document)


@router.get("/documents/{document_id}/artifacts/{artifact_id}/sources")
def sources(document_id: str, artifact_id: str,
    user: Annotated[User, Depends(get_current_user)], db: Annotated[Session, Depends(get_db)]) -> dict:
    return artifact_sources(db, user.id, document_id, artifact_id)

@router.post("/documents/{document_id}/generate", response_model=LearningArtifactResponse)
def generate(
    document_id: str,
    data: GenerateLearningRequest,
    http_request: Request,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> LearningArtifactResponse:
    # No prompt text reaches AI until document ownership is verified.
    document = owned_processed_document(db, user.id, document_id)
    with request_usage_scope(db, owner_id=user.id, document_id=document.id,
                             origin="learning_v1", trace_id=http_request.state.request_id):
        return run_generation(db, document, data, settings)

@router.get("/documents/{document_id}/artifacts", response_model=list[LearningArtifactResponse])
def list_artifacts(
    document_id: str,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> list[LearningArtifactResponse]:
    document = db.scalar(select(Document.id).where(
        Document.id == document_id, Document.owner_id == user.id,
    ))
    if document is None:
        raise HTTPException(status_code=404, detail="Document not found")
    rows = db.scalars(select(LearningArtifact).where(
        LearningArtifact.document_id == document_id,
    ).order_by(LearningArtifact.created_at.desc(), LearningArtifact.id.desc())).all()
    return [to_public_response(row) for row in rows]
