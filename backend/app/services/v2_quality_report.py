"""Read-only v2 operational report, not a gold benchmark or release approval.

Usage inside Backend container: python -m app.services.v2_quality_report
Counts are actual PostgreSQL records. Prints no user names, PDF text, secrets,
or generated answer keys. CLI is operator-only; never expose as public endpoint.
"""
from __future__ import annotations

import json
from collections import Counter
from sqlalchemy import select
from app.db.models import AIJobV2, AIGenerationRunV2
from app.db.session import get_session_factory


def summarize(jobs, runs) -> dict:
    statuses = Counter(j.status for j in jobs)
    kinds = Counter(j.job_type for j in jobs)
    generation = [j for j in jobs if j.job_type == "learning_generate"]
    run_by_id = {r.job_id: r for r in runs}
    accepted = requested = missing = 0
    for job in generation:
        run = run_by_id.get(job.id)
        if not run:
            continue
        data = run.validation_json or {}
        accepted += max(0, int(data.get("accepted", 0)))
        requested += max(0, int(data.get("requested", 0)))
        missing += max(0, int(data.get("missing", 0)))
    return {
        "report_type": "v2_operational_only_not_gold_benchmark",
        "total_jobs": len(jobs), "status_counts": dict(statuses),
        "job_type_counts": dict(kinds),
        "generation_runs": len(runs),
        "requested_items_in_persisted_runs": requested,
        "accepted_items_in_persisted_runs": accepted,
        "missing_items_in_persisted_runs": missing,
        "gold_accuracy": None, "gold_recall": None,
        "production_release_approved": False,
        "limitations": ["no_gold_benchmark", "no_load_test", "no_real_gemini_bge_integration_test"],
    }


def main() -> None:
    with get_session_factory()() as db:
        jobs = db.scalars(select(AIJobV2)).all()
        runs = db.scalars(select(AIGenerationRunV2)).all()
        print(json.dumps(summarize(jobs,runs), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
