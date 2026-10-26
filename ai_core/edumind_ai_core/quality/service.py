"""Hard gates precede DQS; all candidates remain visible in evaluation reports."""

from collections import Counter
from datetime import datetime, timezone
from hashlib import sha256
from typing import Sequence
import json

from edumind_ai_core.contracts.base import ContractModel
from edumind_ai_core.contracts.content import LearningContentCandidate, MCQContent
from edumind_ai_core.contracts.knowledge import EvidenceReference, KnowledgeUnit
from edumind_ai_core.contracts.quality import ComponentScores, CoverageResult, DataQualityReport, QualityGateResult, Score
from edumind_ai_core.contracts.source import SourceChunk
from edumind_ai_core.quality.duplicates import DuplicateDetector
from edumind_ai_core.quality.scoring import (
    CompletenessEvaluator, ConceptCoverageEvaluator, ConsistencyEvaluator, DQSCalculator,
    GroundingEvaluator, factual_claims,
)
from edumind_ai_core.quality.validation import EvidenceValidator, SchemaValidator


class QualityGateConfig(ContractModel):
    minimum_dqs: Score = 0.80
    minimum_grounding: Score = 1.0
    threshold_version: str = "uncalibrated-engineering-v1"


def _candidate_id(candidate: object) -> str:
    if isinstance(candidate, LearningContentCandidate):
        return candidate.artifact_id
    if isinstance(candidate, dict):
        key = candidate.get("artifact_id")
        if isinstance(key, str) and key.strip():
            return key.strip()
    try:
        representation = json.dumps(candidate, sort_keys=True, ensure_ascii=False, default=str)
    except (TypeError, ValueError):
        representation = type(candidate).__name__
    return "invalid-" + sha256(representation.encode("utf-8")).hexdigest()[:24]


class QualityGateService:
    def __init__(
        self, *, config: QualityGateConfig | None = None,
        grounding: GroundingEvaluator | None = None,
        consistency: ConsistencyEvaluator | None = None,
        duplicate_detector: DuplicateDetector | None = None,
    ):
        self.config = config or QualityGateConfig()
        self.grounding = grounding or GroundingEvaluator()
        self.consistency = consistency or ConsistencyEvaluator()
        self.duplicates = duplicate_detector or DuplicateDetector()

    def evaluate(
        self, candidate: object, *, knowledge_units: Sequence[KnowledgeUnit],
        evidence: Sequence[EvidenceReference], chunks: Sequence[SourceChunk],
        coverage: CoverageResult | None = None, peers: Sequence[LearningContentCandidate] = (),
    ) -> QualityGateResult:
        artifact_id = _candidate_id(candidate)
        checked, failures = SchemaValidator().validate(candidate)
        warnings = ["acceptance_thresholds_not_calibrated", "answer_content_grounding_rubric"]
        scores = ComponentScores(format_validity=1.0 if checked is not None else 0.0)
        claims, matches, refs = (), (), ()
        scope_id = coverage.scope_id if coverage and coverage.score is not None else None
        if checked is not None:
            refs, units, evidence_failures, evidence_warnings = EvidenceValidator().validate(
                checked, knowledge_units, evidence, chunks,
            )
            failures += evidence_failures
            warnings.extend(evidence_warnings)
            if not failures:
                assessed = self.grounding.evaluate(factual_claims(checked, units), refs)
                claims = assessed.claims
                consistent, consistency_failures = self.consistency.evaluate(checked, units, refs, assessed)
                failures += consistency_failures
                matches = self.duplicates.detect(checked, peers)
                if isinstance(checked.payload, MCQContent) and any(
                    match.status == "confirmed_duplicate" for match in matches
                ):
                    failures += ("confirmed_duplicate_mcq",)
                scores = ComponentScores(
                    grounding=assessed.score, completeness=CompletenessEvaluator().evaluate(checked),
                    consistency=consistent, coverage=coverage.score if coverage else None,
                    uniqueness=self.duplicates.uniqueness_score(matches), format_validity=1.0,
                )
                if any(match.status == "candidate_for_review" for match in matches):
                    warnings.append("semantic_duplicate_requires_review")
        dqs = DQSCalculator.calculate(scores)
        reasons = list(failures)
        if failures:
            status = "rejected"
        elif any(claim.status == "unsupported" for claim in claims):
            status = "rejected"
            reasons.append("unsupported_answer_claim")
        elif dqs is None or "knowledge_unit_needs_review" in warnings:
            status = "needs_review"
            warnings.append("components_not_evaluated")
        elif scores.grounding < self.config.minimum_grounding:
            status = "rejected"
            reasons.append("grounding_below_configured_threshold")
        elif dqs < self.config.minimum_dqs:
            status = "rejected"
            reasons.append("dqs_below_configured_threshold")
        else:
            status = "accepted"
        return QualityGateResult(
            artifact_id=artifact_id, validation_status=status, dqs=dqs, component_scores=scores,
            hard_failures=tuple(dict.fromkeys(failures)), warnings=tuple(dict.fromkeys(warnings)),
            evidence_ids=checked.evidence_ids if checked else (), rejection_reasons=tuple(dict.fromkeys(reasons)),
            grounding_claims=claims, duplicate_matches=matches, coverage_scope_id=scope_id,
            validation_timestamp=datetime.now(timezone.utc), threshold_version=self.config.threshold_version,
        )

    def evaluate_set(
        self, candidates: Sequence[object], *, knowledge_units: Sequence[KnowledgeUnit],
        evidence: Sequence[EvidenceReference], chunks: Sequence[SourceChunk],
        reference_concept_ids: Sequence[str] | None = None, coverage_scope_id: str | None = None,
        existing_peers: Sequence[LearningContentCandidate] = (),
    ) -> DataQualityReport:
        valid_candidates = []
        for candidate in candidates:
            checked, _ = SchemaValidator().validate(candidate)
            if checked:
                valid_candidates.append(checked)
        coverage = ConceptCoverageEvaluator().evaluate(
            valid_candidates, reference_concept_ids, scope_id=coverage_scope_id,
        )
        # Uniqueness is against the preceding schema-valid candidates in input order.
        # This counts duplicate excess artifacts and preserves the first occurrence.
        results, peers = [], list(existing_peers)
        for candidate in candidates:
            result = self.evaluate(candidate, knowledge_units=knowledge_units, evidence=evidence,
                                   chunks=chunks, coverage=coverage, peers=peers)
            results.append(result)
            checked, _ = SchemaValidator().validate(candidate)
            if checked:
                peers.append(checked)
        counts = Counter(result.validation_status for result in results)
        reasons = Counter(reason for result in results for reason in result.rejection_reasons)
        all_claims = [claim for result in results for claim in result.grounding_claims]
        assessed_claims = [claim for claim in all_claims if claim.status != "uncertain"]
        full_grounding = bool(all_claims) and len(assessed_claims) == len(all_claims) and all(
            result.grounding_claims for result in results
        )
        values = [result.dqs for result in results if result.dqs is not None]
        count = len(results)
        return DataQualityReport(
            candidate_count=count, accepted_count=counts["accepted"], rejected_count=counts["rejected"],
            needs_review_count=counts["needs_review"],
            invalid_schema_rate=sum("invalid_candidate_schema" in r.hard_failures for r in results) / count if count else None,
            duplicate_rate=sum(any(m.status == "confirmed_duplicate" for m in r.duplicate_matches) for r in results) / count if count else None,
            groundedness=sum(claim.status == "supported" for claim in all_claims) / len(all_claims) if full_grounding else None,
            grounding_claim_count=len(all_claims), groundedness_assessed_claim_count=len(assessed_claims),
            concept_coverage=coverage, mean_dqs=sum(values) / len(values) if len(values) == count and count else None,
            dqs_evaluated_count=len(values), rejection_reason_counts=dict(reasons), results=tuple(results),
        )
