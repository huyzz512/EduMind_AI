"""Portable quality reports retain rejected candidates and absent metrics."""

from ..contracts.quality import DataQualityReport


def render_quality_report(report: DataQualityReport, *, mode: str = "not_recorded") -> str:
    def value(item):
        return "NOT YET EVALUATED" if item is None else str(item)

    lines = ["# Data quality report", "", f"Execution mode: **{mode}**", "",
        "Fixture/simulation results do not establish research performance.", "",
        f"Candidates: {report.candidate_count}; accepted: {report.accepted_count}; rejected: {report.rejected_count}; needs_review: {report.needs_review_count}.", "",
        "| Metric | Value | Scope |", "| --- | --- | --- |",
        f"| Invalid Schema Rate | {value(report.invalid_schema_rate)} | All {report.candidate_count} candidates |",
        f"| Duplicate Rate | {value(report.duplicate_rate)} | All candidates, excess confirmed duplicates |",
        f"| Groundedness | {value(report.groundedness)} | {report.groundedness_assessed_claim_count}/{report.grounding_claim_count} claims assessed |",
        f"| Concept Coverage | {value(report.concept_coverage.score)} | {report.concept_coverage.scope_id} |",
        f"| Mean DQS | {value(report.mean_dqs)} | {report.dqs_evaluated_count}/{report.candidate_count} candidates evaluated |",
        "", "## Rejection reasons", ""]
    lines.extend(f"- {key}: {count}" for key, count in sorted(report.rejection_reason_counts.items()))
    lines.extend(["", "## Every candidate", "", "| Artifact | Status | DQS | Reasons/warnings |", "| --- | --- | --- | --- |"])
    for result in report.results:
        reasons = ", ".join((*result.rejection_reasons, *result.warnings)).replace("|", "\\|")
        lines.append(f"| {result.artifact_id.replace('|', '')} | {result.validation_status} | {value(result.dqs)} | {reasons} |")
    lines.extend(["", "Thresholds are uncalibrated engineering settings. Human correctness and learning efficacy are NOT YET EVALUATED."])
    return "\n".join(lines) + "\n"
