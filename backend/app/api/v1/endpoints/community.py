"""Authenticated community library. Sharing is explicit and can be revoked by its owner."""
from typing import Annotated
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import select, delete
from sqlalchemy.orm import Session
from app.api.dependencies import get_current_user
from app.db.models import CommunitySet, CommunityVote, Document, LearningArtifact, User
from app.db.session import get_db
from app.services import community

router = APIRouter(tags=["Community"])
Current = Annotated[User, Depends(get_current_user)]
Database = Annotated[Session, Depends(get_db)]


class PublishRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str = Field(min_length=2, max_length=160)
    artifact_ids: list[str] = Field(min_length=1, max_length=40)
    confirm_rights: bool = False

    @field_validator("title")
    @classmethod
    def meaningful_title(cls, value):
        if len(value.strip()) < 2: raise ValueError("Cần tên bộ học liệu.")
        return value.strip()


class VoteRequest(BaseModel):
    voted: bool


class Selection(BaseModel):
    item_id: str = Field(max_length=64)
    selected_option_id: str = Field(max_length=128)


class QuizRequest(BaseModel):
    answers: list[Selection] = Field(min_length=1, max_length=40)


@router.post("/documents/{document_id}/community", status_code=201)
def publish(document_id: str, data: PublishRequest, user: Current, db: Database):
    return community.publish(db, user.id, document_id, data)


@router.get("/documents/{document_id}/community")
def publication_options(document_id: str, user: Current, db: Database):
    document = db.scalar(select(Document).where(Document.id == document_id, Document.owner_id == user.id))
    if document is None: raise HTTPException(404, "Không tìm thấy tài liệu.")
    old = db.scalar(select(CommunitySet).where(CommunitySet.document_id == document_id))
    artifacts = db.scalars(select(LearningArtifact).where(LearningArtifact.document_id == document_id,
        LearningArtifact.validation_status == "accepted", LearningArtifact.mode == "real_model",
        LearningArtifact.artifact_type.in_(["flashcard", "mcq"])).order_by(LearningArtifact.created_at.desc()).limit(100)).all()
    eligible = []
    for artifact in artifacts:
        probe = CommunitySet(owner_id=user.id, document_id=document_id,
            source_revisions={artifact.id: community.revision(document, artifact)})
        if community.current_artifacts(db, probe) is not None:
            eligible.append({"id": artifact.id, "artifact_type": artifact.artifact_type, "topic": artifact.topic})
    return {"publication": community.summary(db, old, user.id) if old else None,
        "stale": old is not None and community.current_artifacts(db, old) is None, "eligible": eligible}


@router.get("/community")
def browse(user: Current, db: Database, limit: Annotated[int, Query(ge=1, le=24)] = 12,
           offset: Annotated[int, Query(ge=0, le=10000)] = 0):
    rows = db.scalars(select(CommunitySet).order_by(CommunitySet.created_at.desc(), CommunitySet.id)
        .offset(offset).limit(limit + 1)).all()
    return {"items": [community.summary(db, row, user.id) for row in rows[:limit] if community.current_artifacts(db, row) is not None],
        "next_offset": offset + limit if len(rows) > limit else None}


@router.get("/community/{set_id}")
def read(set_id: str, user: Current, db: Database):
    return community.detail(db, community.get_set(db, set_id), user.id)


@router.delete("/community/{set_id}", status_code=204)
def withdraw(set_id: str, user: Current, db: Database):
    # Stale publications must remain revocable even though they cannot be read.
    row = db.scalar(select(CommunitySet).where(CommunitySet.id == set_id, CommunitySet.owner_id == user.id).with_for_update())
    if row is None: raise HTTPException(404, "Không tìm thấy bộ học liệu của bạn.")
    db.execute(delete(CommunitySet).where(CommunitySet.id == row.id)); db.commit()


@router.put("/community/{set_id}/vote")
def vote(set_id: str, data: VoteRequest, user: Current, db: Database):
    row = community.get_set(db, set_id, lock=True)
    if row.owner_id == user.id: raise HTTPException(403, "Không thể bình chọn cho bộ học liệu của chính mình.")
    old = db.get(CommunityVote, (row.id, user.id))
    if data.voted and old is None: db.add(CommunityVote(set_id=row.id, user_id=user.id))
    elif not data.voted and old is not None: db.delete(old)
    db.commit()
    return community.summary(db, row, user.id)


@router.post("/community/{set_id}/study")
def study(set_id: str, user: Current, db: Database):
    row = community.get_set(db, set_id, lock=True)
    if not row.snapshot_json["flashcards"]: raise HTTPException(409, "Hãy nộp Quiz để ghi nhận lượt học.")
    community.record_study(db, row, user.id); db.commit()
    return community.summary(db, row, user.id)


@router.post("/community/{set_id}/quiz")
def submit(set_id: str, data: QuizRequest, user: Current, db: Database):
    return community.grade(db, community.get_set(db, set_id, lock=True), user.id, data.answers)
