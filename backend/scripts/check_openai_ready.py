"""Read-only readiness report for OpenAI-backed V2 preparation/non-QA generation.

Run from backend/: python -m scripts.check_openai_ready
Never prints credentials or submits a provider request.
"""
import json

from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import BACKEND_DIR, get_settings
from app.db.session import get_session_factory
from app.services.preparation_identity import preparation_embedding_revision
from app.workers.health import worker_active


def main():
    settings = get_settings()
    checks = {
        "real_model_mode": settings.llm_mode == "real_model",
        "openai_key_configured": bool(settings.openai_api_key and settings.openai_api_key.strip()),
        "pipeline_enabled": settings.ai_pipeline_v2_enabled,
        "queue_enabled": settings.ai_v2_queue_enabled,
        "preparation_enabled": settings.ai_v2_preparation_enabled,
        "generation_enabled": settings.ai_v2_generation_enabled,
        "jwt_configured": bool(settings.jwt_secret_key and len(settings.jwt_secret_key) >= 32),
        "database_current": False,
        "v2_worker_online": False,
    }
    report = {"scope": "V2 OpenAI preparation and non-QA generation", "checks": checks,
        "models": {"extraction": settings.extraction_model,
                   "generation": settings.learning_llm_model or settings.llm_model,
                   "review": settings.review_llm_model},
        "embedding_mode": settings.embedding_mode, "paid_requests_sent": 0}
    try:
        report["preparation_embedding_revision"] = preparation_embedding_revision(settings)
    except ValueError:
        checks["embedding_revision_configured"] = False
    config = Config(str(BACKEND_DIR / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND_DIR.parent / "database/migrations"))
    expected = set(ScriptDirectory.from_config(config).get_heads())
    try:
        with get_session_factory()() as db:
            actual = set(db.scalars(text("SELECT version_num FROM alembic_version")))
            checks["database_current"] = actual == expected
            report["database_revision"] = sorted(actual)
            if checks["database_current"]:
                checks["v2_worker_online"] = worker_active(db, "v2")
                report["pdf_worker_online"] = worker_active(db, "pdf")
    except (SQLAlchemyError, RuntimeError, ValueError):
        report["database_status"] = "unavailable_or_not_migrated"
    report["ready"] = all(checks.values())
    report["missing"] = [key for key, value in checks.items() if not value]
    report["qa_enabled"] = settings.ai_v2_qa_enabled
    print(json.dumps(report, ensure_ascii=True, indent=2))
    raise SystemExit(0 if report["ready"] else 1)


if __name__ == "__main__":
    main()
