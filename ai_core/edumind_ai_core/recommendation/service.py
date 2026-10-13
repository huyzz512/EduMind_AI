"""Hamilton apportionment and deterministic fallback for 60/30/10 practice."""

import random
from collections.abc import Mapping, Sequence
from fractions import Fraction

from edumind_ai_core.bkt.engine import _probability, classify_mastery
from edumind_ai_core.contracts.learning import (
    RecommendationDistribution, RecommendationQuestion, RecommendationRequest,
    RecommendationResult,
)

CATEGORIES = ("weak", "medium", "strong")


def allocate_counts(count: int, distribution: RecommendationDistribution | None = None) -> dict[str, int]:
    """Largest remainders; ties prefer weak, then medium, then strong."""
    if type(count) is not int or count < 0:
        raise ValueError("count must be a nonnegative integer")
    policy = distribution or RecommendationDistribution()
    weights = {category: Fraction(str(getattr(policy, category))) for category in CATEGORIES}
    total_weight = sum(weights.values())
    quotas = {category: count * weight / total_weight for category, weight in weights.items()}
    counts = {category: quota.numerator // quota.denominator for category, quota in quotas.items()}
    remaining = count - sum(counts.values())
    order = sorted(CATEGORIES, key=lambda category: (-(quotas[category] - counts[category]), CATEGORIES.index(category)))
    for category in order[:remaining]:
        counts[category] += 1
    return counts


class RecommendationService:
    def recommend(
        self, request: RecommendationRequest, pool: Sequence[RecommendationQuestion],
        mastery_by_concept: Mapping[str, float],
    ) -> RecommendationResult:
        """Primary-concept classification; rejected/unreviewed items are excluded."""
        ids = [question.question_id for question in pool]
        if len(ids) != len(set(ids)):
            raise ValueError("Question pool contains duplicate question IDs")
        for mastery in mastery_by_concept.values():
            _probability(mastery, "mastery")
        groups: dict[str, list[RecommendationQuestion]] = {category: [] for category in CATEGORIES}
        missing = set()
        for question in sorted(pool, key=lambda item: item.question_id):
            if question.validation_status != "accepted":
                continue
            concept = question.primary_concept_id
            if concept not in mastery_by_concept:
                missing.add(concept)
            category = classify_mastery(mastery_by_concept.get(concept, request.cold_start_mastery), request.thresholds)
            groups[category].append(question)
        rng = random.Random(request.seed)
        for group in groups.values():
            rng.shuffle(group)
        requested = allocate_counts(request.requested_count, request.requested_distribution)
        actual = dict.fromkeys(CATEGORIES, 0)
        selected: list[RecommendationQuestion] = []
        reasons = [f"cold_start_assumption:{concept}" for concept in sorted(missing)]
        leftovers = {}
        for category in CATEGORIES:
            taken = min(requested[category], len(groups[category]))
            selected.extend(groups[category][:taken])
            actual[category] += taken
            leftovers[category] = groups[category][taken:]
            if taken < requested[category]:
                reasons.append(f"insufficient_{category}_pool")
        # Fill deficits from remaining weak items first, then medium and strong.
        for category in CATEGORIES:
            needed = request.requested_count - len(selected)
            extra = leftovers[category][:needed]
            selected.extend(extra)
            actual[category] += len(extra)
        size = len(selected)
        if size < request.requested_count:
            reasons.append("insufficient_total_eligible_pool")
        return RecommendationResult(
            learner_id=request.learner_id, requested_count=request.requested_count,
            selected_question_ids=tuple(question.question_id for question in selected),
            selected_concept_ids=tuple(sorted({question.primary_concept_id for question in selected})),
            requested_distribution=request.requested_distribution, requested_counts=requested,
            actual_counts=actual,
            actual_distribution=RecommendationDistribution(**{key: value / size for key, value in actual.items()}) if size else None,
            fallback_reasons=tuple(reasons), status="complete" if size == request.requested_count else "insufficient_pool",
            seed=request.seed, policy_version=request.policy_version,
            threshold_version=request.thresholds.threshold_version,
        )
