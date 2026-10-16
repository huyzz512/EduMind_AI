"""Metrics report missing evidence as null and retain denominators and methods."""

import math
from collections.abc import Iterable, Sequence
from typing import Annotated, Literal

from pydantic import Field, model_validator

from ..contracts.base import ContractModel, NonEmptyStr
from .gold import HumanEvaluationRecord

FiniteNonnegative = Annotated[float, Field(ge=0, allow_inf_nan=False)]


class MetricResult(ContractModel):
    status: Literal["evaluated", "not_evaluated"]
    value: FiniteNonnegative | None
    numerator: FiniteNonnegative | None
    denominator: FiniteNonnegative | None
    unit: NonEmptyStr = "fraction"
    method: NonEmptyStr
    reason: str | None = None

    @model_validator(mode="after")
    def coherent_counts(self) -> "MetricResult":
        if self.status == "evaluated":
            if self.value is None or self.numerator is None or not self.denominator:
                raise ValueError("Evaluated metric requires counts and positive denominator")
            if not math.isclose(self.value, self.numerator / self.denominator, rel_tol=1e-12, abs_tol=1e-12):
                raise ValueError("Metric does not match numerator/denominator")
            if self.unit == "fraction" and self.value > 1:
                raise ValueError("Fractions cannot exceed one")
        elif self.value is not None or not self.reason:
            raise ValueError("Unmeasured metric needs null value and reason")
        return self


def unmeasured(method: str, reason: str, *, denominator: float | None = None) -> MetricResult:
    return MetricResult(status="not_evaluated", value=None, numerator=None,
                        denominator=denominator, method=method, reason=reason)


def ratio(numerator: int | float, denominator: int | float, *, method: str, unit: str = "fraction") -> MetricResult:
    for value in (numerator, denominator):
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0:
            raise ValueError("Metric counts must be finite and nonnegative")
    if denominator == 0:
        if numerator:
            raise ValueError("Nonzero numerator with zero denominator")
        return unmeasured(method, "zero_denominator", denominator=0.0)
    return MetricResult(status="evaluated", value=numerator / denominator,
                        numerator=float(numerator), denominator=float(denominator), unit=unit, method=method)


def coverage(covered: Iterable[str], reference: Iterable[str], *, method: str) -> MetricResult:
    actual, expected = set(covered), set(reference)
    if not actual.issubset(expected):
        raise ValueError("Covered IDs must belong to the reference scope")
    return ratio(len(actual), len(expected), method=method)


def source_coverage(covered: Iterable[str], reference: Iterable[str]) -> MetricResult:
    """Fraction of reference source chunk IDs cited by valid evidence."""
    return coverage(covered, reference, method="reference_source_chunks_with_valid_citations")


def concept_coverage(covered: Iterable[str], reference: Iterable[str]) -> MetricResult:
    return coverage(covered, reference, method="covered_reference_concept_ids")


def correctness(records: Sequence[HumanEvaluationRecord], *, allow_fixture: bool = False) -> MetricResult:
    eligible = [r for r in records if r.annotation_status == "human_reviewed" or
                (allow_fixture and r.annotation_status == "developer_fixture")]
    ids = [r.artifact_id for r in eligible]
    if len(ids) != len(set(ids)):
        raise ValueError("Adjudicate multiple reviewers before computing correctness")
    decided = [r for r in eligible if r.correctness != "uncertain"]
    return ratio(sum(r.correctness == "correct" for r in decided), len(decided),
                 method="adjudicated_correct_over_decided_labels" + (":fixture_allowed" if allow_fixture else ""))


def processing_latency(milliseconds: Sequence[float]) -> MetricResult:
    if any(isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) or v < 0 for v in milliseconds):
        raise ValueError("Latency samples must be finite nonnegative milliseconds")
    return ratio(sum(milliseconds), len(milliseconds), method="wall_clock_arithmetic_mean", unit="milliseconds")


def weak_topic_selection_rate(weak_count: int, total_selected: int) -> MetricResult:
    return ratio(weak_count, total_selected, method="selected_primary_weak_concept_questions")


def retrieval_metrics(ranked_ids: Sequence[str], relevant_ids: Sequence[str] | None, *, k: int,
                      labels_complete: bool = False) -> dict[str, MetricResult]:
    if type(k) is not int or k < 1:
        raise ValueError("k must be a positive integer")
    if len(ranked_ids) != len(set(ranked_ids)):
        raise ValueError("Retrieval ranking must not contain duplicates")
    methods = {"recall_at_k": f"recall@{k}", "precision_at_k": f"precision@{k}:fixed_k_denominator",
               "mrr": f"reciprocal_rank@{k}"}
    if relevant_ids is None or not labels_complete:
        return {key: unmeasured(method, "complete_relevance_labels_required") for key, method in methods.items()}
    relevant = set(relevant_ids)
    hits = [i for i, key in enumerate(ranked_ids[:k], 1) if key in relevant]
    # Queries explicitly labelled as having no relevant chunk are retained for precision.
    # Recall and RR are undefined for this scope, not perfect scores.
    return {"recall_at_k": ratio(len(hits), len(relevant), method=methods["recall_at_k"]),
            "precision_at_k": ratio(len(hits), k, method=methods["precision_at_k"]),
            "mrr": ratio(1 / hits[0] if hits else 0, 1, method=methods["mrr"]) if relevant
                   else unmeasured(methods["mrr"], "no_relevant_items")}


def mean_metrics(samples: Sequence[MetricResult], *, method: str) -> MetricResult:
    measured = [m.value for m in samples if m.status == "evaluated"]
    return ratio(sum(measured), len(measured), method=method)
