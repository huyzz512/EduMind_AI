"""Private, operator-only export of saved v2 predictions for independent human review.

No provider calls, inferred gold labels, public answer-key endpoint or file overwrite.
"""
import argparse
from hashlib import sha256
import json
import math
from pathlib import Path

from sqlalchemy import select

from app.db.models import AIJobV2, AIGenerationRunV2, Document
from app.db.session import get_session_factory
from edumind_ai_core.v2.contracts import GenerationOutput
from edumind_ai_core.v2.evaluation import EvaluationCase, EvaluationManifest, SavedPrediction
from edumind_ai_core.v2.qa_evaluation import QAReviewBundle
from edumind_ai_core.v2.qa_review_form import render_qa_review_form
from app.services.v2_qa_review_export import qa_review_case, export_content_reviews


def source_split(document_hash: str) -> str:
    # Every artifact/model/run of the same PDF stays on the same side of the split.
    return "test" if int(document_hash[:8], 16) % 5 == 0 else "development"


def export_saved_predictions(db, *, owner_id: str, experiment_id: str, output_dir: Path,
                             source_type: str, job_ids=(), limit: int = 200, content_review_bindings=()):
    if not owner_id or not 1 <= limit <= 1000:
        raise ValueError("Explicit owner and limit 1..1000 are required")
    if output_dir.exists():
        raise FileExistsError("Preserve prior exports; choose a new output directory")
    stmt = (select(AIGenerationRunV2, AIJobV2, Document)
        .join(AIJobV2, AIJobV2.id == AIGenerationRunV2.job_id)
        .join(Document, Document.id == AIJobV2.document_id)
        .where(AIJobV2.owner_id == owner_id, Document.owner_id == owner_id,
               AIJobV2.job_type == "learning_generate", AIJobV2.status == "completed")
        .order_by(AIGenerationRunV2.created_at, AIGenerationRunV2.id))
    if job_ids:
        stmt = stmt.where(AIJobV2.id.in_(job_ids))
    rows = db.execute(stmt.limit(limit + 1)).all()
    if len(rows) > limit:
        raise ValueError("Export limit exceeded; select a smaller set of job IDs")
    cases, predictions, queue, methods, qa_cases = [], [], [], set(), []
    skipped = {"stale_runs": 0, "invalid_outputs": 0,"qa_context_unavailable":0}
    for run, job, document in rows:
        if document.sha256 != job.request_json.get("document_sha256"):
            skipped["stale_runs"] += 1
            continue
        raw_outputs = run.artifact_json.get("outputs", [])
        if not isinstance(raw_outputs, list):
            skipped["invalid_outputs"] += 1
            continue
        latency = (run.validation_json or {}).get("generation_latency_ms")
        if type(latency) not in (int, float) or not math.isfinite(latency) or latency < 0:
            latency = None
        for raw in raw_outputs:
            try:
                output = GenerationOutput.model_validate(raw)
                if output.artifact.document_id != document.id or output.artifact.source_document_hash != document.sha256:
                    raise ValueError("Source mismatch")
            except (TypeError, ValueError):
                skipped["invalid_outputs"] += 1
                continue
            artifact = output.artifact
            case_id = "case-" + sha256(f"{job.id}:{artifact.artifact_id}".encode()).hexdigest()[:24]
            method = f"v2:{artifact.model}:{artifact.prompt_version}"
            methods.add(method)
            encoded = json.dumps(artifact.model_dump(mode="json"), ensure_ascii=False,
                sort_keys=True, separators=(",", ":")).encode("utf-8")
            fingerprint = sha256(encoded).hexdigest()
            if artifact.kind=="qa":
                try:
                    qa_cases.append(qa_review_case(db,run,job,document,output,case_id=case_id,
                        split=source_split(document.sha256),prediction_sha256=fingerprint))
                except (KeyError,TypeError,ValueError):
                    skipped["qa_context_unavailable"]+=1
            cases.append(EvaluationCase(case_id=case_id, document_id=document.id,
                document_sha256=document.sha256, artifact_kind=artifact.kind,
                language=job.request_json.get("generation", {}).get("language", "vi"),
                source_type=source_type, split=source_split(document.sha256), gold_annotation_status="draft"))
            predictions.append(SavedPrediction(case_id=case_id, method=method,
                artifact=artifact, validation=output.validation,
                # Batch wall time belongs to the job; do not duplicate it per MCQ.
                latency_ms=latency if len(raw_outputs) == 1 else None,
                prediction_sha256=fingerprint))
            queue.append({"case_id": case_id, "method": method, "prediction_sha256": fingerprint,
                "job_id": job.id, "review_status": "draft", "reviewer_ref": None,
                "reviewed_at": None, "rubric_version": "v2-human-1", "scores": None,
                "unsupported_claims": None, "factual_claims": None})
    if not predictions:
        raise ValueError("No current, valid completed predictions for this owner/scope")
    manifest = EvaluationManifest(experiment_id=experiment_id, rubric_version="v2-human-1",
        cases=tuple(cases), methods=tuple(sorted(methods)), predictions=tuple(predictions), reviews=())
    qa_bundle=QAReviewBundle(experiment_id=experiment_id,cases=tuple(qa_cases))
    content_records = export_content_reviews(db, owner_id=owner_id,
        document_ids={case.document_id for case in cases}, bindings=content_review_bindings)
    metadata = {"export_type": "saved_predictions_for_review_not_controlled_ab_experiment",
        "qa_review_cases":len(qa_cases),"qa_calibration_eligible":sum(c.retrieval is not None for c in qa_cases),
        "predictions": len(predictions), "human_reviews": 0, "skipped": skipped,
        "content_review_records": len(content_records),
        "content_review_annotation_statuses": [record.annotation_status for record in content_records],
        "limitations": ["Private artifacts include MCQ answer keys; keep this directory private.",
            "Model output is never a human gold annotation.",
            "Legacy timing and per-artifact batch cost are unmeasured.",
            "Runs without a saved artifact cannot be evaluated by this manifest.",
            "content_human_evaluations.json contains explicitly bound V1 content annotations, not V2 QA gold."]}
    output_dir.mkdir(parents=True, exist_ok=False)
    for name, data in (("manifest.json", manifest.model_dump(mode="json")),
                       ("draft_reviews.json", queue), ("export_metadata.json", metadata),
                       ("qa_review_bundle.json",qa_bundle.model_dump(mode="json")),
                       ("content_human_evaluations.json", [record.model_dump(mode="json") for record in content_records])):
        with (output_dir / name).open("x", encoding="utf-8") as handle:
            json.dump(data, handle, ensure_ascii=False, indent=2)
    (output_dir/"qa_review.html").write_text(render_qa_review_form(qa_bundle),encoding="utf-8")
    return metadata


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output_dir", type=Path)
    parser.add_argument("--owner-id", required=True)
    parser.add_argument("--experiment-id", required=True)
    parser.add_argument("--source-type", required=True,
        choices=["born_digital", "table", "code", "ocr", "complex_layout"])
    parser.add_argument("--job-id", action="append", default=[])
    parser.add_argument("--limit", type=int, default=200)
    parser.add_argument("--content-review-bindings", type=Path,
        help="Private JSON array: review_id, gold_record_id, rubric_version; optional explicit human labels")
    args = parser.parse_args()
    bindings = json.loads(args.content_review_bindings.read_text(encoding="utf-8")) if args.content_review_bindings else []
    if not isinstance(bindings, list):
        parser.error("content-review-bindings must contain a JSON array")
    with get_session_factory()() as db:
        result = export_saved_predictions(db, owner_id=args.owner_id, experiment_id=args.experiment_id,
            output_dir=args.output_dir, source_type=args.source_type, job_ids=args.job_id, limit=args.limit,
            content_review_bindings=bindings)
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
