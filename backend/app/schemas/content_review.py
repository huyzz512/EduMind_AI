from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, field_validator

TargetType = Literal["artifact", "quiz_item"]


class ReviewProposal(BaseModel):
    model_config = ConfigDict(extra="forbid")
    target_type: TargetType
    target_id: str = Field(min_length=1, max_length=128)
    expected_revision: str = Field(pattern=r"^[a-f0-9]{64}$")
    client_request_id: str = Field(pattern=r"^[a-zA-Z0-9-]{16,64}$")
    reason: Literal["knowledge_error", "text_formula_error", "ambiguous_answer"]
    suggestion: str = Field(min_length=5, max_length=4000)

    @field_validator("suggestion")
    @classmethod
    def meaningful(cls, value):
        if len(value.strip()) < 5:
            raise ValueError("Provide a meaningful proposal")
        return value.strip()


class ReviewDecision(BaseModel):
    model_config = ConfigDict(extra="forbid")
    decision: Literal["verified", "dismissed"]
    note: str = Field(min_length=5, max_length=4000)
    expected_revision: str = Field(pattern=r"^[a-f0-9]{64}$")

    @field_validator("note")
    @classmethod
    def meaningful(cls, value):
        if len(value.strip()) < 5:
            raise ValueError("Provide a meaningful decision")
        return value.strip()
