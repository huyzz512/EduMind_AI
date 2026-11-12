"""Reproducible v2 evaluation of saved, source-identified predictions.

This module never calls a provider and never creates human/gold labels.
"""

import argparse
import json
import statistics
from collections import defaultdict
from hashlib import sha256
from pathlib import Path
from typing import Annotated, Literal

from pydantic import AwareDatetime, Field, model_validator

from edumind_ai_core.contracts.base import ContractModel, Identifier, NonEmptyStr, SHA256
from edumind_ai_core.v2.contracts import Artifact, ArtifactKind, ValidationResult


class EvaluationCase(ContractModel):
    case_id: Identifier
    document_id: Identifier
    document_sha256: SHA256
    artifact_kind: ArtifactKind
    language: NonEmptyStr
    source_type: Literal["born_digital", "table", "code", "ocr", "complex_layout"]
    split: Literal["development", "test"]
    gold_annotation_status: Literal["draft", "human_reviewed"]
    gold_annotator_ref: Identifier | None = None
    gold_reviewed_at: AwareDatetime | None = None
    gold_ref: NonEmptyStr | None = None
    gold_sha256: SHA256 | None = None

    @model_validator(mode="after")
    def reviewed_gold(self) -> "EvaluationCase":
        if self.gold_annotation_status == "human_reviewed" and (
            not self.gold_annotator_ref or not self.gold_reviewed_at or
            not self.gold_ref or not self.gold_sha256
        ):
            raise ValueError("Reviewed gold needs an identified human, timestamp and hashed annotation reference")
        return self


class SavedPrediction(ContractModel):
    case_id: Identifier
    method: NonEmptyStr
    artifact: Artifact
    validation: ValidationResult
    latency_ms: Annotated[float, Field(ge=0, allow_inf_nan=False)] | None = None
    input_tokens: Annotated[int, Field(strict=True, ge=0)] | None = None
    output_tokens: Annotated[int, Field(strict=True, ge=0)] | None = None
    prediction_sha256: SHA256

    @model_validator(mode="after")
    def fingerprint(self) -> "SavedPrediction":
        if self.artifact.artifact_id != self.validation.artifact_id:
            raise ValueError("Prediction validation identity mismatch")
        encoded = json.dumps(self.artifact.model_dump(mode="json"), ensure_ascii=False,
                             sort_keys=True, separators=(",", ":")).encode("utf-8")
        if sha256(encoded).hexdigest() != self.prediction_sha256:
            raise ValueError("Saved prediction was modified after hashing")
        return self


class HumanRubric(ContractModel):
    correctness: Annotated[int, Field(strict=True, ge=1, le=5)]
    grounding: Annotated[int, Field(strict=True, ge=1, le=5)]
    coverage: Annotated[int, Field(strict=True, ge=1, le=5)]
    clarity: Annotated[int, Field(strict=True, ge=1, le=5)]
    pedagogy: Annotated[int, Field(strict=True, ge=1, le=5)]
    non_duplication: Annotated[int, Field(strict=True, ge=1, le=5)]
    ambiguity: Annotated[int, Field(strict=True, ge=1, le=5)] | None = None
    distractor_quality: Annotated[int, Field(strict=True, ge=1, le=5)] | None = None
    coherence: Annotated[int, Field(strict=True, ge=1, le=5)] | None = None
    relationship_quality: Annotated[int, Field(strict=True, ge=1, le=5)] | None = None


class HumanReview(ContractModel):
    case_id: Identifier
    method: NonEmptyStr
    prediction_sha256: SHA256
    reviewer_ref: Identifier
    reviewed_at: AwareDatetime
    rubric_version: NonEmptyStr
    scores: HumanRubric
    unsupported_claims: Annotated[int, Field(strict=True, ge=0)]
    factual_claims: Annotated[int, Field(strict=True, ge=0)]

    @model_validator(mode="after")
    def claim_counts(self) -> "HumanReview":
        if self.unsupported_claims > self.factual_claims:
            raise ValueError("Unsupported claim count exceeds total")
        return self


class EvaluationManifest(ContractModel):
    experiment_id: Identifier
    rubric_version: NonEmptyStr
    cases: tuple[EvaluationCase, ...]
    methods: tuple[NonEmptyStr, ...]
    predictions: tuple[SavedPrediction, ...]
    reviews: tuple[HumanReview, ...] = ()

    @model_validator(mode="after")
    def identities(self) -> "EvaluationManifest":
        # Revalidate nested instances as model_copy(update=...) bypasses validators.
        for case in self.cases:
            EvaluationCase.model_validate(case.model_dump())
        cases = {c.case_id: c for c in self.cases}
        if len(cases) != len(self.cases) or len(set(self.methods)) != len(self.methods):
            raise ValueError("Duplicate cases or methods")
        by_doc: dict[str, set[str]] = defaultdict(set)
        for case in self.cases:
            by_doc[case.document_sha256].add(case.split)
        if any(len(splits) > 1 for splits in by_doc.values()):
            raise ValueError("Document hash leaks across development/test")
        predictions = {(p.case_id, p.method): p for p in self.predictions}
        if len(predictions) != len(self.predictions):
            raise ValueError("Duplicate prediction for case/method")
        for prediction in self.predictions:
            case = cases.get(prediction.case_id)
            if case is None or prediction.method not in self.methods:
                raise ValueError("Prediction outside experiment")
            if prediction.artifact.document_id != case.document_id or prediction.artifact.source_document_hash != case.document_sha256:
                raise ValueError("Prediction source identity mismatch")
            if prediction.artifact.kind != case.artifact_kind:
                raise ValueError("Prediction artifact kind mismatch")
        seen_reviews = set()
        for review in self.reviews:
            key = (review.case_id, review.method)
            case = cases.get(review.case_id)
            prediction = predictions.get(key)
            if key in seen_reviews or case is None or prediction is None:
                raise ValueError("Duplicate/unknown human review")
            seen_reviews.add(key)
            if case.gold_annotation_status != "human_reviewed":
                raise ValueError("Human review requires human-reviewed gold")
            if review.rubric_version != self.rubric_version or review.prediction_sha256 != prediction.prediction_sha256:
                raise ValueError("Review rubric/fingerprint mismatch")
            if case.artifact_kind == "mcq" and (review.scores.ambiguity is None or review.scores.distractor_quality is None):
                raise ValueError("MCQ review needs ambiguity/distractor scores")
            if case.artifact_kind == "mindmap" and (review.scores.coherence is None or review.scores.relationship_quality is None):
                raise ValueError("Mindmap review needs coherence/relationship scores")
        return self


def _percentile(values: list[float], percentile: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    index = max(0, min(len(ordered) - 1, int((len(ordered) * percentile + .999999) - 1)))
    return ordered[index]


def evaluate_manifest(manifest: EvaluationManifest) -> dict:
    cases = {c.case_id: c for c in manifest.cases}
    results = {}
    for method in manifest.methods:
        rows = [p for p in manifest.predictions if p.method == method]
        reviews = [r for r in manifest.reviews if r.method == method and cases[r.case_id].split == "test"]
        test_rows = [p for p in rows if cases[p.case_id].split == "test"]
        accepted = sum(p.validation.status == "accepted" for p in test_rows)
        scored = [r for r in reviews if r.factual_claims > 0]
        claims = sum(r.factual_claims for r in scored)
        unsupported = sum(r.unsupported_claims for r in scored)
        quality = sum(min(r.scores.correctness, r.scores.grounding, r.scores.coverage,
                          r.scores.clarity, r.scores.pedagogy, r.scores.non_duplication) >= 4
                      for r in reviews)
        results[method] = {
            "prediction_count": len(rows), "test_count": len(test_rows),
            "accepted_rate": accepted / len(test_rows) if test_rows else None,
            "latency_p50_ms": _percentile([p.latency_ms for p in test_rows if p.latency_ms is not None], .50),
            "latency_p95_ms": _percentile([p.latency_ms for p in test_rows if p.latency_ms is not None], .95),
            "latency_measured_count": sum(p.latency_ms is not None for p in test_rows),
            "mean_input_tokens": statistics.mean([p.input_tokens for p in test_rows if p.input_tokens is not None])
                                 if any(p.input_tokens is not None for p in test_rows) else None,
            "mean_output_tokens": statistics.mean([p.output_tokens for p in test_rows if p.output_tokens is not None])
                                  if any(p.output_tokens is not None for p in test_rows) else None,
            "human_review_count": len(reviews),
            "human_quality_4_of_5_rate": quality / len(reviews) if reviews else None,
            "unsupported_claim_rate": unsupported / claims if claims else None,
            "unsupported_claim_denominator": claims,
        }
    targets = {"pdfs": 20, "qa": 100, "summary": 50, "flashcard": 100, "mcq": 100, "mindmap": 30}
    reviewed_cases = [c for c in manifest.cases if c.gold_annotation_status == "human_reviewed"]
    unique_pdfs = len({c.document_sha256 for c in reviewed_cases})
    kinds = {kind: sum(c.artifact_kind == kind for c in reviewed_cases) for kind in targets if kind != "pdfs"}
    candidate_coverage = {"pdfs": len({c.document_sha256 for c in manifest.cases}),
                          **{kind: sum(c.artifact_kind == kind for c in manifest.cases)
                             for kind in targets if kind != "pdfs"}}
    return {"experiment_id": manifest.experiment_id, "rubric_version": manifest.rubric_version,
            "methods": results, "gold_coverage": {"pdfs": unique_pdfs, **kinds},
            "candidate_coverage": candidate_coverage,
            "gold_targets": targets,
            "limitations": ["Unreviewed predictions do not count toward human quality or unsupported-claim metrics.",
                            "Latency describes saved runs; platform P95 requires deployed load tests."]}


def render_report(result: dict) -> str:
    lines = [f"# AI Pipeline v2 benchmark — {result['experiment_id']}", "",
             f"Rubric: `{result['rubric_version']}`", "",
             "| Method | Test n | Accepted | P95 ms | Human n | Quality ≥4/5 | Unsupported claims |",
             "|---|---:|---:|---:|---:|---:|---:|"]
    for name, metrics in result["methods"].items():
        fmt = lambda value: "unmeasured" if value is None else f"{value:.3f}"
        lines.append(f"| {name} | {metrics['test_count']} | {fmt(metrics['accepted_rate'])} | "
                     f"{fmt(metrics['latency_p95_ms'])} | {metrics['human_review_count']} | "
                     f"{fmt(metrics['human_quality_4_of_5_rate'])} | {fmt(metrics['unsupported_claim_rate'])} |")
    lines += ["", "## Gold coverage", ""]
    for kind, target in result["gold_targets"].items():
        lines.append(f"- {kind}: {result['gold_coverage'][kind]}/{target}")
    lines += ["", "## Limitations", ""]
    lines += [f"- {item}" for item in result["limitations"]]
    return "\n".join(lines) + "\n"


def verify_gold_references(manifest: EvaluationManifest, base_dir: Path) -> None:
    """Ensure reviewed gold annotations exist and match their frozen hashes."""
    base = base_dir.resolve()
    for case in manifest.cases:
        if case.gold_annotation_status != "human_reviewed":
            continue
        relative = Path(case.gold_ref)
        if relative.is_absolute() or ".." in relative.parts:
            raise ValueError(f"Gold reference must be relative: {case.case_id}")
        target = (base / relative).resolve()
        if not target.is_relative_to(base) or not target.is_file():
            raise FileNotFoundError(f"Gold reference is missing or outside manifest directory: {case.case_id}")
        if sha256(target.read_bytes()).hexdigest() != case.gold_sha256:
            raise ValueError(f"Gold annotation hash mismatch: {case.case_id}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate saved AI v2 predictions without provider calls")
    parser.add_argument("manifest", type=Path)
    parser.add_argument("output_dir", type=Path)
    args = parser.parse_args()
    manifest = EvaluationManifest.model_validate_json(args.manifest.read_text(encoding="utf-8"))
    verify_gold_references(manifest, args.manifest.parent)
    if args.output_dir.exists():
        raise FileExistsError("Output directory already exists; preserve prior experiment")
    result = evaluate_manifest(manifest)
    args.output_dir.mkdir(parents=True)
    (args.output_dir / "results.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (args.output_dir / "report.md").write_text(render_report(result), encoding="utf-8")


if __name__ == "__main__":
    main()
