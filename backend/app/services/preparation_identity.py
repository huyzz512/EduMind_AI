"""Preparation provenance is independent of whether local vectors are enabled."""
from app.core.config import Settings


def preparation_embedding_revision(settings: Settings) -> str:
    """Keep pinned revisions; never invent a real-vector revision when missing."""
    if settings.bge_model_revision:
        return settings.bge_model_revision
    if settings.embedding_mode == "real_model":
        raise ValueError("model_revision_missing")
    return "fixture_test" if settings.embedding_mode == "fixture_test" else "none"
