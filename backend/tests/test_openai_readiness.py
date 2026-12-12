"""OpenAI-only preparation is independent of local vector-model installation."""
import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session
from test_learning import sample
from test_token_optimization import chunks_and_prepared
from app.core.config import Settings
from app.db.models import Document, SourceChunk, DocumentAIState
from app.services.retrieval_pg import chunk_from_db
from app.services.preparation_identity import preparation_embedding_revision
from app.services.v2_preparation import PostgresPreparationRepository, preparation_input, PreparationFailure
from app.services.v2_generation import load_generation_sources, GenerationFailure
from app.services.learning import prepared_knowledge


@pytest.mark.parametrize("mode,revision,expected", [
    ("disabled", None, "none"), ("disabled", "", "none"),
    ("fixture_test", None, "fixture_test"), ("real_model", "pinned-bge-revision", "pinned-bge-revision"),
    ("disabled", "existing-pin", "existing-pin"),
])
def test_preparation_embedding_identity_is_explicit_and_keeps_existing_pins(mode, revision, expected):
    settings = Settings(_env_file=None, embedding_mode=mode, bge_model_revision=revision)
    assert preparation_embedding_revision(settings) == expected


def test_real_vectors_still_require_a_pinned_revision():
    with pytest.raises(ValueError, match="model_revision_missing"):
        preparation_embedding_revision(Settings(_env_file=None, embedding_mode="real_model"))


def test_openai_defaults_and_cors_use_the_single_browser_origin():
    settings = Settings(_env_file=None)
    assert settings.llm_model == settings.review_llm_model == "gpt-4o-mini"
    assert settings.extraction_model == "gpt-4o-mini"
    assert {f"http://{host}:{port}" for host in ("localhost", "127.0.0.1") for port in (3000,)} == set(settings.cors_origins)
    override = Settings(_env_file=None, llm_model="gpt-4.1-mini", learning_llm_model="custom-generation", llm_fast_model="custom-fast", review_llm_model="custom-review")
    assert override.extraction_model == "custom-fast"
    assert override.learning_llm_model == "custom-generation" and override.review_llm_model == "custom-review"


@pytest.mark.parametrize("mode,expected", [("disabled", "none"), ("fixture_test", "fixture_test")])
def test_v1_v2_preparation_and_generation_share_embedding_fallback_without_weakening_stale_guards(sample, mode, expected):
    _client, engine, settings, _alice, _bob, doc_id, _other = sample
    settings = settings.model_copy(update={"embedding_mode": mode, "bge_model_revision": None})
    with Session(engine) as db:
        document = db.get(Document, doc_id)
        request = preparation_input(db, document, settings)
        assert request.identity.embedding_revision == expected
        assert request.authorized_document_ids == (doc_id,)
        chunks = tuple(chunk_from_db(row) for row in db.scalars(select(SourceChunk).where(SourceChunk.document_id == doc_id)).all())
        _, prepared = chunks_and_prepared(docid=doc_id, model=settings.extraction_model, revision=expected, chunks=chunks)
        PostgresPreparationRepository(db, prepared.identity).save(prepared.identity.cache_key, prepared)
        state = db.scalar(select(DocumentAIState).where(DocumentAIState.document_id == doc_id))
        restored, loaded = load_generation_sources(db, document, state, settings)
        assert restored.identity == request.identity and {chunk.chunk_id for chunk in loaded} == {chunk.chunk_id for chunk in chunks}
        units, evidence = prepared_knowledge(db, document, chunks, settings)
        assert units and evidence  # Existing V1 learning reuses the same preparation.
        changed = settings.model_copy(update={"bge_model_revision": "new-index-revision"})
        assert preparation_input(db, document, changed).identity.cache_key != request.identity.cache_key
        with pytest.raises(GenerationFailure, match="preparation_model_revision_mismatch"):
            load_generation_sources(db, document, state, changed)
        assert prepared_knowledge(db, document, chunks, changed) is None
        missing_pin = settings.model_copy(update={"embedding_mode": "real_model"})
        with pytest.raises(PreparationFailure, match="model_revision_missing"):
            preparation_input(db, document, missing_pin)
        with pytest.raises(GenerationFailure, match="model_revision_missing"):
            load_generation_sources(db, document, state, missing_pin)


def test_preparation_rejects_invalid_core_lineage_with_a_safe_failure(sample, monkeypatch):
    from pydantic import ValidationError
    from types import SimpleNamespace
    from edumind_ai_core.v2.contracts import PreparationOutput
    from app.services.v2_preparation import prepare_document
    _client, engine, settings, _alice, _bob, doc_id, _other = sample
    settings = settings.model_copy(update={"ai_v2_preparation_enabled": True,
        "llm_mode": "real_model", "openai_api_key": "offline-test-only"})
    _, prepared = chunks_and_prepared(docid=doc_id, model=settings.extraction_model,
                                     revision="fixture_test")
    payload = prepared.model_dump(mode="json")
    payload["identity"]["extraction_model"] = "different-resolved-snapshot"
    with pytest.raises(ValidationError) as invalid:
        PreparationOutput.model_validate(payload)
    def reject(*args, **kwargs):
        raise invalid.value
    monkeypatch.setattr("app.services.v2_preparation.KnowledgePreparer.prepare", reject)
    provider = SimpleNamespace(counter=lambda task: SimpleNamespace(model=settings.extraction_model))
    with Session(engine) as db:
        document = db.get(Document, doc_id)
        with pytest.raises(PreparationFailure, match="^invalid_preparation_output$") as failure:
            prepare_document(db, document, settings, expected_sha256=document.sha256, provider=provider)
        assert failure.value.__cause__ is None
        assert not db.scalars(select(DocumentAIState)).all()
