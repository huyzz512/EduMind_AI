"""Two-state Bayesian Knowledge Tracing with explicit impossible observations."""

import math
from collections.abc import Iterable
from numbers import Real
from typing import Literal

from edumind_ai_core.contracts.learning import (
    BKTMasteryResult, BKTObservation, BKTParameters, MasteryThresholds,
)


class ImpossibleObservationError(ValueError):
    """The supplied observation has zero likelihood under these parameters."""


def _probability(value: float, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, Real):
        raise ValueError(f"{name} must be a finite probability")
    if not math.isfinite(value) or not 0 <= value <= 1:
        raise ValueError(f"{name} must be in [0, 1]")
    return float(value)


def initialize_mastery(parameters: BKTParameters | None = None) -> float:
    return (parameters or BKTParameters()).p_l0


def predict_correct_probability(prior: float, *, slip: float, guess: float) -> float:
    p = _probability(prior, "prior")
    s = _probability(slip, "slip")
    g = _probability(guess, "guess")
    return p * (1 - s) + (1 - p) * g


def posterior_mastery(prior: float, is_correct: bool, *, slip: float, guess: float) -> float:
    p = _probability(prior, "prior")
    s = _probability(slip, "slip")
    g = _probability(guess, "guess")
    if type(is_correct) is not bool:
        raise ValueError("is_correct must be a boolean")
    known_likelihood = 1 - s if is_correct else s
    unknown_likelihood = g if is_correct else 1 - g
    known_mass = p * known_likelihood
    likelihood = known_mass + (1 - p) * unknown_likelihood
    if likelihood == 0:
        raise ImpossibleObservationError("Observation has zero likelihood")
    return known_mass / likelihood


def update_mastery(prior: float, is_correct: bool, *, slip: float, guess: float, transition: float) -> float:
    t = _probability(transition, "transition")
    posterior = posterior_mastery(prior, is_correct, slip=slip, guess=guess)
    return posterior + (1 - posterior) * t


def classify_mastery(mastery: float, thresholds: MasteryThresholds | None = None) -> Literal["weak", "medium", "strong"]:
    p = _probability(mastery, "mastery")
    policy = thresholds or MasteryThresholds()
    if p < policy.weak_below:
        return "weak"
    return "medium" if p < policy.strong_from else "strong"


class BKTService:
    """Update only the primary concept; transaction/duplicate IDs stay outside."""

    def __init__(self, thresholds: MasteryThresholds | None = None) -> None:
        self.thresholds = thresholds or MasteryThresholds()

    def update(self, observation: BKTObservation, *, prior_mastery: float | None = None) -> BKTMasteryResult:
        parameters = observation.parameters
        prior = prior_mastery if prior_mastery is not None else observation.prior_mastery
        prior = initialize_mastery(parameters) if prior is None else _probability(prior, "prior")
        posterior = posterior_mastery(prior, observation.is_correct, slip=parameters.p_s, guess=parameters.p_g)
        next_mastery = posterior + (1 - posterior) * parameters.p_t
        return BKTMasteryResult(
            observation_id=observation.observation_id, learner_id=observation.learner_id,
            concept_id=observation.primary_concept_id, prior_mastery=prior,
            posterior_mastery=posterior, mastery_next=next_mastery,
            predicted_correct_probability=predict_correct_probability(prior, slip=parameters.p_s, guess=parameters.p_g),
            mastery_category=classify_mastery(next_mastery, self.thresholds),
            parameter_version=parameters.parameter_version, threshold_version=self.thresholds.threshold_version,
            observed_at=observation.observed_at,
        )


def simulate_learning_sequence(
    observations: Iterable[BKTObservation], *, thresholds: MasteryThresholds | None = None,
) -> tuple[BKTMasteryResult, ...]:
    """Offline sequence replay, preserving learner/concept isolation and order.

    Reject duplicates/out-of-order records rather than silently updating twice.
    Simulation is an algorithm check and does not establish learning efficacy.
    """
    service = BKTService(thresholds)
    mastery: dict[tuple[str, str], float] = {}
    last_times = {}
    seen: set[str] = set()
    results = []
    for observation in observations:
        if observation.observation_id in seen:
            raise ValueError("Duplicate observation_id in simulation")
        seen.add(observation.observation_id)
        key = (observation.learner_id, observation.primary_concept_id)
        if key in last_times and observation.observed_at < last_times[key]:
            raise ValueError("Observations must be ordered per learner and primary concept")
        if key in mastery and observation.prior_mastery is not None:
            if abs(observation.prior_mastery - mastery[key]) > 1e-9:
                raise ValueError("Recorded prior_mastery disagrees with simulation history")
        result = service.update(observation, prior_mastery=mastery.get(key))
        mastery[key] = result.mastery_next
        last_times[key] = observation.observed_at
        results.append(result)
    return tuple(results)
