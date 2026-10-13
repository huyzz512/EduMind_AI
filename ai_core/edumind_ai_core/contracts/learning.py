"""Versioned BKT and recommendation contracts, independent of Quiz sessions."""

from typing import Annotated, Literal

from pydantic import AwareDatetime, Field, StrictBool, model_validator

from .base import ContractModel, Identifier, NonEmptyStr, NonNegativeInt

Probability = Annotated[float, Field(strict=True, ge=0, le=1, allow_inf_nan=False)]


class BKTParameters(ContractModel):
    p_l0: Probability = 0.4
    p_t: Probability = 0.1
    p_s: Probability = 0.1
    p_g: Probability = 0.25
    parameter_version: NonEmptyStr = "assumed-v1"
    calibration_status: Literal["assumed", "fitted"] = "assumed"


class MasteryThresholds(ContractModel):
    weak_below: Probability = 0.5
    strong_from: Probability = 0.8
    threshold_version: NonEmptyStr = "assumed-v1"

    @model_validator(mode="after")
    def validate_order(self) -> "MasteryThresholds":
        if self.weak_below >= self.strong_from:
            raise ValueError("weak_below must be less than strong_from")
        return self


class BKTObservation(ContractModel):
    schema_version: Literal["0.1.0"] = "0.1.0"
    observation_id: Identifier
    learner_id: Identifier
    question_id: Identifier
    primary_concept_id: Identifier
    concept_ids: tuple[Identifier, ...] = ()
    is_correct: StrictBool
    observed_at: AwareDatetime
    prior_mastery: Probability | None = None
    parameters: BKTParameters = Field(default_factory=BKTParameters)

    @model_validator(mode="after")
    def validate_primary_concept(self) -> "BKTObservation":
        if self.concept_ids and self.primary_concept_id not in self.concept_ids:
            raise ValueError("primary_concept_id must belong to concept_ids")
        if len(set(self.concept_ids)) != len(self.concept_ids):
            raise ValueError("concept_ids must be unique")
        return self


class BKTMasteryResult(ContractModel):
    schema_version: Literal["0.1.0"] = "0.1.0"
    observation_id: Identifier
    learner_id: Identifier
    concept_id: Identifier
    prior_mastery: Probability
    posterior_mastery: Probability
    mastery_next: Probability
    predicted_correct_probability: Probability
    mastery_category: Literal["weak", "medium", "strong"]
    parameter_version: NonEmptyStr
    threshold_version: NonEmptyStr
    algorithm_version: NonEmptyStr = "bkt-v1"
    observed_at: AwareDatetime
    multi_concept_policy: Literal["primary_only"] = "primary_only"


class RecommendationQuestion(ContractModel):
    question_id: Identifier
    primary_concept_id: Identifier
    concept_ids: tuple[Identifier, ...] = ()
    validation_status: Literal["accepted", "rejected", "needs_review"]

    @model_validator(mode="after")
    def validate_primary(self) -> "RecommendationQuestion":
        if self.concept_ids and self.primary_concept_id not in self.concept_ids:
            raise ValueError("primary_concept_id must belong to concept_ids")
        if len(set(self.concept_ids)) != len(self.concept_ids):
            raise ValueError("concept_ids must be unique")
        return self


class RecommendationDistribution(ContractModel):
    weak: Probability = 0.6
    medium: Probability = 0.3
    strong: Probability = 0.1

    @model_validator(mode="after")
    def validate_sum(self) -> "RecommendationDistribution":
        if abs(self.weak + self.medium + self.strong - 1.0) > 1e-9:
            raise ValueError("Distribution weights must sum to one")
        return self


class RecommendationRequest(ContractModel):
    learner_id: Identifier
    requested_count: NonNegativeInt
    seed: NonNegativeInt = 42
    requested_distribution: RecommendationDistribution = Field(default_factory=RecommendationDistribution)
    thresholds: MasteryThresholds = Field(default_factory=MasteryThresholds)
    cold_start_mastery: Probability = 0.4
    policy_version: NonEmptyStr = "primary-hamilton-v1"


class RecommendationResult(ContractModel):
    schema_version: Literal["0.1.0"] = "0.1.0"
    learner_id: Identifier
    requested_count: NonNegativeInt
    selected_question_ids: tuple[Identifier, ...]
    selected_concept_ids: tuple[Identifier, ...]
    requested_distribution: RecommendationDistribution
    requested_counts: dict[str, NonNegativeInt]
    actual_counts: dict[str, NonNegativeInt]
    actual_distribution: RecommendationDistribution | None
    fallback_reasons: tuple[NonEmptyStr, ...]
    status: Literal["complete", "insufficient_pool"]
    seed: NonNegativeInt
    policy_version: NonEmptyStr
    threshold_version: NonEmptyStr

    @model_validator(mode="after")
    def validate_counts(self) -> "RecommendationResult":
        categories = {"weak", "medium", "strong"}
        if set(self.requested_counts) != categories or set(self.actual_counts) != categories:
            raise ValueError("Count dictionaries must contain weak, medium and strong")
        selected = len(self.selected_question_ids)
        if len(set(self.selected_question_ids)) != selected:
            raise ValueError("Selected question IDs must be unique")
        if sum(self.requested_counts.values()) != self.requested_count:
            raise ValueError("Requested counts must sum to requested_count")
        if sum(self.actual_counts.values()) != selected or selected > self.requested_count:
            raise ValueError("Actual counts must match the selected questions")
        expected_status = "complete" if selected == self.requested_count else "insufficient_pool"
        if self.status != expected_status:
            raise ValueError("Status must agree with the selected question count")
        if selected == 0 and self.actual_distribution is not None:
            raise ValueError("No selected questions means undefined actual distribution")
        if selected and self.actual_distribution is None:
            raise ValueError("Selected questions require an actual distribution")
        if self.actual_distribution is not None:
            for category, count in self.actual_counts.items():
                if abs(getattr(self.actual_distribution, category) - count / selected) > 1e-9:
                    raise ValueError("Actual distribution must agree with actual_counts")
        return self
