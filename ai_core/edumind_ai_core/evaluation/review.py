"""Apply human review to saved predictions without rerunning paid inference."""

import csv
from hashlib import sha256
import json
from pathlib import Path

from .benchmark import BenchmarkConfig, prediction_fingerprint, render_benchmark_report, write_json
from .gold import GoldDataset, HumanEvaluationRecord
from .metrics import concept_coverage, correctness, ratio, unmeasured


def evaluate_saved_run(run_directory: Path, human_evaluations: tuple[HumanEvaluationRecord, ...], *,
                       output_directory: Path) -> dict:
    def read(name):
        return json.loads((run_directory / name).read_text(encoding="utf-8"))

    config = BenchmarkConfig.model_validate(read("config.json"))
    gold = GoldDataset.model_validate(read("gold.json"))
    result = read("benchmark_results.json")
    rows = read("raw_predictions.json")
    if result["experiment_id"] != config.experiment_id or result["dataset_version"] != gold.dataset_version:
        raise ValueError("Saved experiment/gold identity mismatch")
    by_id = {row["artifact_id"]: row for row in rows}
    if len(by_id) != len(rows) or len(rows) != len(config.queries) * len(config.methods):
        raise ValueError("Saved prediction matrix is incomplete or duplicated")
    gold_by_id = {record.record_id: record for record in gold.records}
    query_by_id = {query.query_id: query for query in config.queries}
    for row in rows:
        if row["query_id"] not in query_by_id or row["method"] not in config.methods:
            raise ValueError("Prediction outside configured experiment")
        if row["artifact_id"] != f"{config.experiment_id}:{row['method']}:{row['query_id']}":
            raise ValueError("Prediction artifact ID mismatch")
        if row["answer"] and row["prediction_sha256"] != prediction_fingerprint(row["answer"]):
            raise ValueError("Saved prediction content fingerprint mismatch")
    seen = set()
    for review in human_evaluations:
        row = by_id.get(review.artifact_id)
        if row is None or review.artifact_id in seen:
            raise ValueError("Unknown/repeated artifact; adjudicate reviewers first")
        seen.add(review.artifact_id)
        if review.gold_record_id != query_by_id[row["query_id"]].gold_record_id or review.gold_record_id not in gold_by_id:
            raise ValueError("Review references a different gold question")
        if review.prediction_sha256 is None or review.prediction_sha256 != row["prediction_sha256"]:
            raise ValueError("Review prediction fingerprint does not match saved content")
        if review.rubric_version != gold.rubric_version:
            raise ValueError("Review rubric differs from frozen gold rubric")
        if review.annotation_status == "human_reviewed" and gold.provenance != "human_annotated":
            raise ValueError("Human research evaluation requires human-annotated gold")
    for method, group in result["comparison"].items():
        eligible = [r for r in human_evaluations if by_id[r.artifact_id]["method"] == method and
            (r.annotation_status == "human_reviewed" or
             (config.mode == "fixture_test" and r.annotation_status == "developer_fixture"))]
        decided = [r for r in eligible if r.grounding != "uncertain"]
        gold_concepts = {gold_by_id[q.gold_record_id].concept_id for q in config.queries if q.gold_record_id}
        covered = {concept for r in eligible for concept in r.concept_ids}
        group["metrics"]["correctness"] = correctness(eligible, allow_fixture=config.mode == "fixture_test").model_dump(mode="json")
        group["metrics"]["human_labelled_artifact_rate"] = ratio(len(eligible), group["sample_count"],
            method="reviewed_artifacts_over_all_attempts").model_dump(mode="json")
        group["metrics"]["human_groundedness"] = ratio(sum(r.grounding == "supported" for r in decided), len(decided),
            method="adjudicated_supported_over_decided_artifact_labels").model_dump(mode="json")
        group["metrics"]["concept_coverage"] = (concept_coverage(covered, gold_concepts) if eligible and gold_concepts
            else unmeasured("reviewed_concepts_over_gold_reference", "reviewed_concept_labels_required")).model_dump(mode="json")
    if config.mode != "fixture_test" and human_evaluations and all(r.annotation_status == "human_reviewed" for r in human_evaluations):
        result["mode"] = "human_annotated_evaluation"
    result["evaluation_source"] = {"experiment_id": config.experiment_id,
        "raw_predictions_sha256": sha256((run_directory / "raw_predictions.json").read_bytes()).hexdigest(),
        "paid_inference_rerun": False, "annotation_count": len(human_evaluations)}
    result["limitations"].append("Human label metrics use reviewed samples only; inspect annotation coverage and uncertain decisions.")
    output_directory.mkdir(parents=True, exist_ok=False)
    write_json(output_directory / "benchmark_results.json", result)
    write_json(output_directory / "human_evaluations.json", [r.model_dump(mode="json") for r in human_evaluations])
    write_json(output_directory / "gold.json", gold.model_dump(mode="json"))
    with (output_directory / "benchmark_report.md").open("x", encoding="utf-8") as stream:
        stream.write(render_benchmark_report(result))
    with (output_directory / "comparison.csv").open("x", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["method", "metric", "status", "value", "numerator", "denominator"])
        for method, group in result["comparison"].items():
            for metric, values in group["metrics"].items():
                writer.writerow([method, metric, values["status"], values["value"], values["numerator"], values["denominator"]])
    return result
