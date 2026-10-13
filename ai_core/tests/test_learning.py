"""BKT reference calculations and isolated, reproducible recommendation tests."""

from datetime import datetime, timedelta, timezone
from fractions import Fraction

import pytest
from pydantic import ValidationError

from edumind_ai_core.bkt import (
    BKTService, ImpossibleObservationError, classify_mastery, initialize_mastery,
    posterior_mastery, predict_correct_probability, simulate_learning_sequence, update_mastery,
)
from edumind_ai_core.contracts.learning import (
    BKTObservation, BKTParameters, MasteryThresholds, RecommendationDistribution,
    RecommendationQuestion, RecommendationRequest,
)
from edumind_ai_core.recommendation import RecommendationService, allocate_counts


def observation(index=0, correct=True, **overrides):
    values = dict(observation_id=f"fixture-{index}", learner_id="learner-fixture",
                  question_id=f"q-{index}", primary_concept_id="tcp", is_correct=correct,
                  observed_at=datetime(2026, 10, 13, tzinfo=timezone.utc) + timedelta(seconds=index))
    values.update(overrides)
    return BKTObservation(**values)


def test_reference_bayesian_update_for_correct_and_incorrect_answers():
    assert posterior_mastery(0.4, True, slip=0.1, guess=0.25) == pytest.approx(float(Fraction(12, 17)))
    assert posterior_mastery(0.4, False, slip=0.1, guess=0.25) == pytest.approx(float(Fraction(4, 49)))
    assert update_mastery(0.4, True, slip=0.1, guess=0.25, transition=0.1) == pytest.approx(float(Fraction(25, 34)))
    assert predict_correct_probability(0.4, slip=0.1, guess=0.25) == pytest.approx(0.51)


@pytest.mark.parametrize("prior,correct,slip,guess", [(0, True, 0.1, 0), (1, False, 0, 0.2)])
def test_zero_likelihood_observations_raise_instead_of_nan(prior, correct, slip, guess):
    with pytest.raises(ImpossibleObservationError):
        posterior_mastery(prior, correct, slip=slip, guess=guess)


@pytest.mark.parametrize("prior", [0.0, 1.0])
@pytest.mark.parametrize("correct", [True, False])
def test_valid_boundary_priors_remain_probabilities(prior, correct):
    value = update_mastery(prior, correct, slip=0.1, guess=0.25, transition=0.1)
    assert 0 <= value <= 1
    assert value == pytest.approx(0.1 if prior == 0 else 1)


@pytest.mark.parametrize("value", [True, -0.1, 1.1, float("nan"), float("inf"), "0.4"])
def test_invalid_probabilities_rejected_by_functions_and_schema(value):
    with pytest.raises(ValueError):
        predict_correct_probability(value, slip=0.1, guess=0.25)
    with pytest.raises(ValidationError):
        BKTParameters(p_l0=value)


def test_boolean_observation_required_and_transition_zero_or_one():
    with pytest.raises(ValueError):
        posterior_mastery(0.4, 1, slip=0.1, guess=0.25)
    assert update_mastery(0.4, False, slip=0.1, guess=0.25, transition=1.0) == 1
    assert update_mastery(0.4, True, slip=0.1, guess=0.25, transition=0.0) == posterior_mastery(0.4, True, slip=0.1, guess=0.25)


@pytest.mark.parametrize("answers", [[True] * 20, [False] * 20, [True, False] * 10])
def test_sequences_are_reproducible_bounded_and_observations_preserved(answers):
    records = [observation(index, correct) for index, correct in enumerate(answers)]
    results = simulate_learning_sequence(records)
    assert results == simulate_learning_sequence(records)
    assert len(results) == len(records)
    assert all(0 <= item.mastery_next <= 1 for item in results)
    for previous, current in zip(results, results[1:]):
        assert current.prior_mastery == previous.mastery_next
    if all(answers):
        assert results[-1].mastery_next > 0.99
    if not any(answers):
        assert results[-1].mastery_next < 0.2


def test_primary_concept_policy_and_learner_isolation():
    first = observation(0, concept_ids=("tcp", "udp"))
    second = observation(1, learner_id="different-learner")
    third = observation(2, primary_concept_id="udp")
    results = simulate_learning_sequence([first, second, third])
    assert [item.concept_id for item in results] == ["tcp", "tcp", "udp"]
    assert all(item.prior_mastery == initialize_mastery() for item in results)
    assert all(item.multi_concept_policy == "primary_only" for item in results)


def test_simulation_rejects_duplicate_ids_out_of_order_and_inconsistent_prior():
    with pytest.raises(ValueError, match="Duplicate"):
        simulate_learning_sequence([observation(0), observation(0)])
    with pytest.raises(ValueError, match="ordered"):
        simulate_learning_sequence([observation(2), observation(1)])
    with pytest.raises(ValueError, match="disagrees"):
        simulate_learning_sequence([observation(0), observation(1, prior_mastery=0.0)])


def test_cold_start_threshold_edges_and_result_json_roundtrip():
    assert BKTService().update(observation()).prior_mastery == 0.4
    assert classify_mastery(0.49) == "weak"
    assert classify_mastery(0.5) == "medium"
    assert classify_mastery(0.8) == "strong"
    with pytest.raises(ValidationError):
        MasteryThresholds(weak_below=0.9, strong_from=0.8)
    result = BKTService().update(observation())
    assert type(result).model_validate_json(result.model_dump_json()) == result


def question(question_id, concept="weak", status="accepted"):
    return RecommendationQuestion(question_id=question_id, primary_concept_id=concept,
                                  validation_status=status, concept_ids=(concept,))


def test_apportionment_gives_exact_60_30_10_for_ten_and_defined_small_counts():
    assert allocate_counts(10) == {"weak": 6, "medium": 3, "strong": 1}
    assert allocate_counts(1) == {"weak": 1, "medium": 0, "strong": 0}
    assert allocate_counts(2) == {"weak": 1, "medium": 1, "strong": 0}
    assert allocate_counts(0) == {"weak": 0, "medium": 0, "strong": 0}
    with pytest.raises(ValueError):
        allocate_counts(True)
    with pytest.raises(ValidationError):
        RecommendationDistribution(weak=0.5, medium=0.2, strong=0.1)


def test_hamilton_allocation_preserves_totals_above_float_integer_precision():
    count = 2**60 + 1
    allocated = allocate_counts(count)
    assert sum(allocated.values()) == count
    assert all(value >= 0 for value in allocated.values())


def test_recommendation_is_seeded_order_independent_and_keeps_eligible_items_only():
    pool = [question(f"{group}-{i}", group) for group in ("weak", "medium", "strong") for i in range(10)]
    pool += [question("rejected", status="rejected"), question("review", status="needs_review")]
    request = RecommendationRequest(learner_id="fixture", requested_count=10)
    service = RecommendationService()
    result = service.recommend(request, pool, {"weak": 0.1, "medium": 0.6, "strong": 0.9})
    assert result.actual_counts == {"weak": 6, "medium": 3, "strong": 1}
    assert result.status == "complete"
    assert len(set(result.selected_question_ids)) == 10
    assert "rejected" not in result.selected_question_ids
    assert "review" not in result.selected_question_ids
    assert result == service.recommend(request, list(reversed(pool)), {"weak": 0.1, "medium": 0.6, "strong": 0.9})


def test_shortage_fallback_records_actual_distribution_and_empty_pool_is_undefined():
    service = RecommendationService()
    request = RecommendationRequest(learner_id="fixture", requested_count=10)
    result = service.recommend(request, [question(f"s-{i}", "strong") for i in range(8)], {"strong": 0.9})
    assert result.status == "insufficient_pool"
    assert result.actual_distribution.strong == 1.0
    assert result.actual_counts == {"weak": 0, "medium": 0, "strong": 8}
    assert "insufficient_weak_pool" in result.fallback_reasons
    empty = service.recommend(request, [], {})
    assert empty.actual_distribution is None
    assert empty.selected_question_ids == ()
    assert empty.status == "insufficient_pool"


def test_cold_start_and_multiconcept_use_only_primary_concept():
    request = RecommendationRequest(learner_id="fixture", requested_count=1)
    item = RecommendationQuestion(question_id="mixed", primary_concept_id="tcp",
                                  concept_ids=("tcp", "udp"), validation_status="accepted")
    result = RecommendationService().recommend(request, [item], {"udp": 1.0})
    assert result.actual_counts["weak"] == 1
    assert result.selected_concept_ids == ("tcp",)
    assert "cold_start_assumption:tcp" in result.fallback_reasons
    with pytest.raises(ValueError, match="duplicate"):
        RecommendationService().recommend(request, [item, item], {})
