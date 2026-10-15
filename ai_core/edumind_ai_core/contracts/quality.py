"""Quality scores retain missing measurements instead of inventing a full DQS."""

from typing import Annotated, Literal

from pydantic import AwareDatetime, Field, model_validator

from edumind_ai_core.contracts.base import ContractModel, Identifier, NonEmptyStr, NonNegativeInt

Score = Annotated[float, Field(strict=True, ge=0, le=1, allow_inf_nan=False)]
WEIGHTS = {"grounding": 0.25, "completeness": 0.20, "consistency": 0.20,
           "coverage": 0.15, "uniqueness": 0.10, "format_validity": 0.10}


class ComponentScores(ContractModel):
    grounding: Score | None = None
    completeness: Score | None = None
    consistency: Score | None = None
    coverage: Score | None = None
    uniqueness: Score | None = None
    format_validity: Score | None = None


class ClaimAssessment(ContractModel):
    claim: NonEmptyStr
    status: Literal["supported", "unsupported", "uncertain"]
    method: Literal["exact_extractive", "injected_judge", "not_evaluated"]


class GroundingResult(ContractModel):
    score: Score | None
    claims: tuple[ClaimAssessment, ...]


class DuplicateMatch(ContractModel):
    artifact_id: Identifier
    duplicate_type: Literal["exact", "normalized", "semantic"]
    status: Literal["confirmed_duplicate", "candidate_for_review"]
    similarity: Annotated[float, Field(ge=-1, le=1, allow_inf_nan=False)] | None = None


class CoverageResult(ContractModel):
    scope_id: Identifier | None
    reference_concept_ids: tuple[Identifier, ...]
    covered_concept_ids: tuple[Identifier, ...]
    missing_concept_ids: tuple[Identifier, ...]
    score: Score | None
    method: Literal["set_of_schema_valid_candidates", "set_of_accepted_artifacts", "not_evaluated"]

    @model_validator(mode="after")
    def check_coverage(self) -> "CoverageResult":
        reference = set(self.reference_concept_ids)
        covered = set(self.covered_concept_ids)
        missing = set(self.missing_concept_ids)
        if any(len(values) != len(set(values)) for values in (
            self.reference_concept_ids, self.covered_concept_ids, self.missing_concept_ids,
        )):
            raise ValueError("Coverage IDs must be unique")
        if covered.intersection(missing) or covered.union(missing) != reference:
            raise ValueError("Coverage must partition the reference concept set")
        if self.score is not None:
            if not reference or self.scope_id is None or self.method == "not_evaluated":
                raise ValueError("Evaluated coverage requires a scope and nonempty reference set")
            if abs(self.score - len(covered) / len(reference)) > 1e-12:
                raise ValueError("Coverage score does not match its set counts")
        elif self.method != "not_evaluated":
            raise ValueError("Missing coverage must be marked not_evaluated")
        return self


class QualityGateResult(ContractModel):
    schema_version: Literal["0.1.0"] = "0.1.0"
    artifact_id: Identifier
    validation_status: Literal["accepted", "rejected", "needs_review"]
    dqs: Score | None
    component_scores: ComponentScores
    hard_failures: tuple[NonEmptyStr, ...] = ()
    warnings: tuple[NonEmptyStr, ...] = ()
    evidence_ids: tuple[Identifier, ...] = ()
    evaluator_version: NonEmptyStr = "quality-v1"
    rejection_reasons: tuple[NonEmptyStr, ...] = ()
    grounding_claims: tuple[ClaimAssessment, ...] = ()
    duplicate_matches: tuple[DuplicateMatch, ...] = ()
    coverage_scope_id: Identifier | None = None
    validation_timestamp: AwareDatetime
    threshold_version: NonEmptyStr
    threshold_calibrated: Literal[False] = False

    @model_validator(mode="after")
    def check_decision(self) -> "QualityGateResult":
        values = self.component_scores.model_dump()
        expected = None if any(value is None for value in values.values()) else sum(
            WEIGHTS[key] * values[key] for key in WEIGHTS
        )
        if (self.dqs is None) != (expected is None) or (
            expected is not None and abs(self.dqs - expected) > 1e-12
        ):
            raise ValueError("DQS must use all six exact weighted components")
        if self.validation_status == "accepted" and (self.hard_failures or self.dqs is None):
            raise ValueError("Accepted artifacts require full DQS and no hard failures")
        if self.hard_failures and self.validation_status != "rejected":
            raise ValueError("Hard validation failures must be rejected")
        if self.component_scores.coverage is not None and self.coverage_scope_id is None:
            raise ValueError("Coverage scores require an explicit scope ID")
        return self

    @property
    def metric_statuses(self) -> dict[str, str]:
        return {key: "not_evaluated" if value is None else "evaluated"
                for key, value in self.component_scores.model_dump().items()}


class DataQualityReport(ContractModel):
    schema_version: Literal["0.1.0"] = "0.1.0"
    candidate_count: NonNegativeInt
    accepted_count: NonNegativeInt
    rejected_count: NonNegativeInt
    needs_review_count: NonNegativeInt
    invalid_schema_rate: Score | None
    duplicate_rate: Score | None
    groundedness: Score | None
    groundedness_assessed_claim_count: NonNegativeInt
    grounding_claim_count: NonNegativeInt
    concept_coverage: CoverageResult
    mean_dqs: Score | None
    dqs_evaluated_count: NonNegativeInt
    rejection_reason_counts: dict[str, NonNegativeInt]
    results: tuple[QualityGateResult, ...]
    denominator_policy: Literal["all_candidates_including_rejections"] = "all_candidates_including_rejections"
    evaluator_version: NonEmptyStr = "quality-v1"

    @model_validator(mode="after")
    def check_counts(self) -> "DataQualityReport":
        if self.candidate_count != len(self.results) or self.candidate_count != (
            self.accepted_count + self.rejected_count + self.needs_review_count
        ):
            raise ValueError("Data quality counts must include every candidate")
        return self
