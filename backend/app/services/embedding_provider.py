"""Explicit embedding provider selection. Never silently substitute fake for real BGE."""
from functools import lru_cache
from pathlib import Path
from fastapi import HTTPException

from edumind_ai_core.embeddings.service import BGEEmbeddingService, FixtureEmbeddingService
from app.core.config import Settings


@lru_cache(maxsize=2)
def _cached_bge_model(path: Path, revision: str, device: str):
    # Load BGE weights once per worker process, not on every HTTP request.
    provider = BGEEmbeddingService(local_path=path, revision=revision, device=device)
    provider.get_model_metadata()  # Fail explicitly if weights are not present.
    return provider


def get_embedding_service(settings: Settings):
    if settings.embedding_mode == "fixture_test":
        # Never allow test vectors in production, even if a setting is misconfigured.
        if settings.environment not in ("development", "test"):
            raise HTTPException(status_code=503, detail="Fixture embedding is forbidden in production")
        return FixtureEmbeddingService(dimension=1024)
    if settings.embedding_mode == "real_model":
        if not settings.bge_model_path or not settings.bge_model_revision:
            raise HTTPException(status_code=503, detail="Local BGE model path and pinned revision required")
        try:
            return _cached_bge_model(
                settings.bge_model_path.resolve(), settings.bge_model_revision, settings.bge_device
            )
        except (RuntimeError, ValueError, FileNotFoundError, OSError) as exc:
            raise HTTPException(status_code=503, detail="BGE-M3 model is not available or misconfigured") from exc
    raise HTTPException(status_code=503, detail="Embedding disabled: configure EMBEDDING_MODE")
