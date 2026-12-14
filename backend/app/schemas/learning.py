"""FastAPI contracts: only accepted candidates can expose their teaching payload."""
from datetime import datetime
from typing import Any, Literal
from pydantic import BaseModel, ConfigDict, Field

class GenerateLearningRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    artifact_type: Literal["summary", "flashcard", "mindmap", "mcq"]
    query: str = Field(min_length=2, max_length=500)
    topic: str = Field(min_length=2, max_length=200)
    top_k: int = Field(default=5, ge=1, le=10)
    token_budget: int = Field(default=1024, ge=32, le=4000)
    # A diversity hint for repeated generation from the same topic. It is not a
    # random seed and never weakens evidence validation or the Quality Gate.
    variation_index: int = Field(default=0, ge=0, le=1000)
    # Required opt-in before source text is sent to an external paid LLM.
    allow_external_processing: bool = False

class LearningArtifactResponse(BaseModel):
    id: str
    document_id: str
    artifact_type: Literal["summary", "flashcard", "mindmap", "mcq"]
    status: Literal["accepted", "needs_review", "rejected"]
    mode: Literal["fixture_test", "real_model"]
    topic: str
    query: str
    created_at: datetime
    dqs: float | None = None
    quality_components: dict[str, float | None] = Field(default_factory=dict)
    warnings: list[str] = Field(default_factory=list)
    rejection_reasons: list[str] = Field(default_factory=list)
    # Null unless accepted. Raw candidate is persisted server-side for auditing.
    payload: dict[str, Any] | None = None
    evidence_ids: list[str] = Field(default_factory=list)
    # Public objective IDs only; no answer keys, factual claims or explanations.
    generation_scope: dict[str, str] | None = None
