"""Response model for student dashboard; no answers or other users' information."""
from datetime import datetime
from typing import Literal
from pydantic import BaseModel, Field


class DashboardSummary(BaseModel):
    total_documents: int = Field(ge=0)
    processed_documents: int = Field(ge=0)
    completed_quizzes: int = Field(ge=0)
    total_questions_answered: int = Field(ge=0)
    correct_answers: int = Field(ge=0)
    # Null means "no finished quiz"; do not fake 0% as performance.
    accuracy_percent: float | None = Field(default=None, ge=0, le=100)
    # Average score across completed quiz sessions, each quiz has equal weight.
    average_quiz_score_percent: float | None = Field(default=None, ge=0, le=100)
    latest_quiz_score_percent: float | None = Field(default=None, ge=0, le=100)


class DashboardQuizPoint(BaseModel):
    session_id: str
    document_id: str
    document_name: str
    submitted_at: datetime
    correct_count: int
    total_questions: int
    score_percent: float = Field(ge=0, le=100)


class DashboardMasteryCounts(BaseModel):
    weak: int = Field(ge=0)
    medium: int = Field(ge=0)
    strong: int = Field(ge=0)
    total: int = Field(ge=0)


class DashboardWeakConcept(BaseModel):
    concept_id: str
    mastery: float = Field(ge=0, le=1)
    category: Literal["weak", "medium", "strong"]
    updated_at: datetime


class ActivityDay(BaseModel):
    date: str
    count: int = Field(ge=0)


class ActivityBadge(BaseModel):
    id: str
    label: str
    earned: bool
    criterion: str


class DashboardActivity(BaseModel):
    timezone: str
    current_streak: int = Field(ge=0)
    longest_streak: int = Field(ge=0)
    xp: int = Field(ge=0)
    days: list[ActivityDay]
    badges: list[ActivityBadge]
    xp_rule: str


class DashboardResponse(BaseModel):
    summary: DashboardSummary
    # Oldest -> newest for drawing a score trend.
    score_trend: list[DashboardQuizPoint]
    # Newest first to display recent activity.
    recent_quizzes: list[DashboardQuizPoint]
    mastery_distribution: DashboardMasteryCounts
    focus_concepts: list[DashboardWeakConcept]
    bkt_parameter_versions: list[str]
    generated_at: datetime
    activity: DashboardActivity | None = None
