"""Public quiz schemas: correct answers are revealed only on /submit."""
from datetime import datetime
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field

class CreateQuizRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    requested_count: int = Field(default=5, ge=1, le=20)
    seed: int = Field(default=42, ge=0)
    concept_id: str | None = Field(default=None, min_length=1, max_length=128)
    topic: str | None = Field(default=None, min_length=1, max_length=200)

class PublicOption(BaseModel):
    option_id: str
    text: str

class PublicQuestion(BaseModel):
    item_id: str
    question_id: str
    question_text: str
    options: list[PublicOption]
    position: int
    # no correct_option_id, no explanation

class QuizSessionResponse(BaseModel):
    id: str
    document_id: str
    status: Literal["in_progress", "submitted"]
    total_questions: int
    created_at: datetime
    selection_status: str
    selection_fallback_reasons: list[str]
    questions: list[PublicQuestion]

class SubmittedAnswer(BaseModel):
    model_config = ConfigDict(extra="forbid")
    item_id: str
    selected_option_id: str

class SubmitQuizRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    answers: list[SubmittedAnswer] = Field(min_length=1, max_length=20)

class GradedAnswer(BaseModel):
    item_id: str
    question_id: str
    source_artifact_id: str | None = None
    selected_option_id: str
    correct_option_id: str
    is_correct: bool
    explanation: str
    evidence_ids: list[str]
    concept_id: str
    mastery_next: float
    mastery_category: str

class QuizResultResponse(BaseModel):
    id: str
    document_id: str
    total_questions: int
    correct_count: int
    score_percent: float
    parameter_version: str
    answers: list[GradedAnswer]

class QuizHistoryItem(BaseModel):
    id: str
    document_id: str
    status: str
    total_questions: int
    correct_count: int | None
    created_at: datetime
    submitted_at: datetime | None

class MasteryResponse(BaseModel):
    concept_id: str
    mastery: float
    mastery_category: Literal["weak", "medium", "strong"]
    parameter_version: str
    updated_at: datetime

class RecommendationResponse(BaseModel):
    selected_question_ids: list[str]
    status: str
    requested_counts: dict[str, int]
    actual_counts: dict[str, int]
    fallback_reasons: list[str]
    # Always send actual counts; 60/30/10 cannot be guaranteed in a small question pool.


class ReviewTarget(BaseModel):
    document_id: str
    concept_id: str
    topic: str
    mastery: float = Field(ge=0, le=1)
    category: Literal["weak", "medium", "strong"]
