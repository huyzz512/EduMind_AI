"""Owner-scoped v2 knowledge preparation preview; no artifact publishing.

Requires explicit consent, a verified PDF hash and *real* OpenAI. Versioned
KnowledgeUnit/Evidence is stored privately in PostgreSQL. No fake accepted output.
"""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from pydantic import SecretStr, ValidationError

from app.core.config import Settings
from app.services.preparation_identity import preparation_embedding_revision
from app.db.models import Document, SourceChunk, DocumentAIState, KnowledgeUnitV2, EvidenceReferenceV2, AIJobV2
from app.services.retrieval_pg import chunk_from_db
from app.services.provider_usage import record_cache_hit
from app.services.context_budget import token_upper_bound
from app.services.v2_jobs import now
from app.services.v2_preparation_lock import preparation_lock
from edumind_ai_core.knowledge.extraction import ExtractionPromptBuilder
from edumind_ai_core.v2.contracts import PreparationIdentity, PreparationInput, PreparationOutput
from edumind_ai_core.v2.preparation import KnowledgePreparer
from edumind_ai_core.v2.provider import TaskProvider, default_profiles

MAX_PREPARATION_CHUNKS = 32  # Cost cap for the v2 preview, never truncate silently.


class PreparationFailure(Exception):
    def __init__(self, code: str):
        self.code = code
        super().__init__(code)


class PostgresPreparationRepository:
    """Atomic versioned persistence. A cache match must be identical in all fields."""

    def __init__(self, db: Session, identity: PreparationIdentity, *, job_id: str | None = None, lease_token: str | None = None):
        self.db = db
        self.identity = identity
        self.job_id = job_id
        self.lease_token = lease_token

    def ensure_live_job(self, *, lock: bool = False) -> None:
        if self.job_id is None:
            return  # Repository can be used by approved migration/testing code.
        stmt = select(AIJobV2.id).where(
            AIJobV2.id == self.job_id, AIJobV2.document_id == self.identity.document_id,
            AIJobV2.lease_token == self.lease_token, AIJobV2.status == "running",
            AIJobV2.lease_until > now(), AIJobV2.cancel_requested.is_(False))
        if lock:
            stmt = stmt.with_for_update()
        valid = self.db.scalar(stmt)
        if valid is None:
            raise PreparationFailure("job_cancelled_or_lease_lost")

    def _state(self, cache_key: str) -> DocumentAIState | None:
        if cache_key != self.identity.cache_key:
            raise ValueError("preparation_cache_identity_mismatch")
        return self.db.scalar(select(DocumentAIState).where(
            DocumentAIState.document_id == self.identity.document_id,
            DocumentAIState.preparation_key == cache_key,
            DocumentAIState.document_hash == self.identity.document_hash))

    def load(self, cache_key: str) -> PreparationOutput | None:
        state = self._state(cache_key)
        if state is None:
            return None
        units = self.db.scalars(select(KnowledgeUnitV2).where(KnowledgeUnitV2.state_id == state.id)
                                .order_by(KnowledgeUnitV2.unit_id)).all()
        evidence = self.db.scalars(select(EvidenceReferenceV2).where(EvidenceReferenceV2.state_id == state.id)
                                   .order_by(EvidenceReferenceV2.evidence_id)).all()
        # Pydantic validates hashes, cross-document evidence, and source lineage again.
        return PreparationOutput.model_validate({
            "identity": state.preparation_json["identity"],
            "status": state.status,
            "provider_runs": state.preparation_json.get("provider_runs", []),
            "units": [row.payload_json for row in units],
            "evidence": [row.payload_json for row in evidence],
        })

    def save(self, cache_key: str, output: PreparationOutput) -> PreparationOutput:
        if cache_key != self.identity.cache_key or output.identity != self.identity:
            raise ValueError("preparation_cache_identity_mismatch")
        self.ensure_live_job(lock=True)
        cached = self.load(cache_key)
        if cached is not None:
            return cached
        state = DocumentAIState(
            document_id=self.identity.document_id,
            document_hash=self.identity.document_hash,
            preparation_key=cache_key,
            contract_version=self.identity.contract_version,
            pipeline_version=self.identity.pipeline_version,
            status=output.status,
            preparation_json={
                "identity": output.identity.model_dump(mode="json"),
                "provider_runs": [run.model_dump(mode="json") for run in output.provider_runs],
            },
        )
        # Verify the source revision is still current BEFORE persisting expensive output.
        doc = self.db.scalar(select(Document).where(
            Document.id == self.identity.document_id,
            Document.sha256 == self.identity.document_hash).with_for_update())
        if doc is None:
            raise PreparationFailure("document_revision_changed")
        try:
            self.db.add(state)
            self.db.flush()
            for wrapped in output.units:
                self.db.add(KnowledgeUnitV2(state_id=state.id,
                    unit_id=wrapped.unit.knowledge_unit_id,
                    content_hash=wrapped.content_sha256,
                    payload_json=wrapped.model_dump(mode="json")))
            for wrapped in output.evidence:
                self.db.add(EvidenceReferenceV2(state_id=state.id,
                    evidence_id=wrapped.reference.evidence_id,
                    quote_hash=wrapped.quote_sha256,
                    payload_json=wrapped.model_dump(mode="json")))
            self.db.commit()
        except IntegrityError:
            self.db.rollback()
            cached = self.load(cache_key)
            if cached is None:
                raise
            return cached
        return output


def preparation_input(db: Session, document: Document, settings: Settings) -> PreparationInput:
    if document.status != "processed":
        raise PreparationFailure("document_not_ready_for_preparation")
    rows = db.scalars(select(SourceChunk).join(Document, Document.id == SourceChunk.document_id)
                      .where(Document.id == document.id, Document.owner_id == document.owner_id,
                             Document.sha256 == document.sha256)
                      .order_by(SourceChunk.chunk_index, SourceChunk.id)
                      .limit(MAX_PREPARATION_CHUNKS + 1)).all()
    if not rows:
        raise PreparationFailure("no_source_chunks")
    if len(rows) > MAX_PREPARATION_CHUNKS:
        raise PreparationFailure("preview_chunk_limit_exceeded")
    if len({r.chunker_version for r in rows}) != 1:
        raise PreparationFailure("mixed_chunk_versions")
    if not settings.extraction_model:
        raise PreparationFailure("model_revision_missing")
    try:
        embedding_revision = preparation_embedding_revision(settings)
    except ValueError:
        raise PreparationFailure("model_revision_missing") from None
    identity = PreparationIdentity(
        document_id=document.id, document_hash=document.sha256,
        chunking_version=rows[0].chunker_version,
        embedding_revision=embedding_revision,
        extraction_model=settings.extraction_model,
        extraction_prompt_version=ExtractionPromptBuilder.version)
    return PreparationInput(identity=identity,
                            chunks=tuple(chunk_from_db(row) for row in rows),
                            allow_external_processing=True,
                            authorized_document_ids=(document.id,))


def prepare_document(db: Session, document: Document, settings: Settings, *,
                     expected_sha256: str, provider=None, counter=None,
                     job_id: str | None = None, lease_token: str | None = None) -> dict:
    """Run on worker only, after physical preflight; injection enables offline tests."""
    if not settings.ai_v2_preparation_enabled or settings.llm_mode != "real_model":
        raise PreparationFailure("preparation_not_enabled")
    if not settings.openai_api_key:
        raise PreparationFailure("openai_not_configured")
    if document.sha256 != expected_sha256:
        raise PreparationFailure("document_revision_changed")
    request = preparation_input(db, document, settings)
    repository = PostgresPreparationRepository(db, request.identity, job_id=job_id, lease_token=lease_token)
    with preparation_lock(db, request.identity.cache_key):
        repository.ensure_live_job()
        output = repository.load(request.identity.cache_key)
        cached = output is not None
        if cached:
            record_cache_hit("v2_extraction")
        if output is None:
            profiles = default_profiles(extraction_model=settings.extraction_model,
                                        review_model=settings.review_llm_model)
            profiles["extraction"] = profiles["extraction"].model_copy(update={
                "context_tokens": min(profiles["extraction"].context_tokens, settings.max_context_tokens)})
            profile = profiles["extraction"]
            real_provider = provider or TaskProvider(
                api_key=SecretStr(settings.openai_api_key), profiles=profiles,
                base_url=settings.openai_base_url)
            real_counter = counter or real_provider.counter("extraction")
            real_counter = ExtractionBudgetCounter(real_counter)
            try:
                output = KnowledgePreparer(provider=real_provider, counter=real_counter,
                                           profile=profile, repository=repository).prepare(request)
            except ValidationError:
                # Preserve strict Core lineage/schema checks, without exposing a
                # raw validation error or treating this as an unknown worker crash.
                raise PreparationFailure("invalid_preparation_output") from None
    return {"preparation_key": request.identity.cache_key,
            "pipeline_version": request.identity.pipeline_version,
            "source_verified": True,
            "status": output.status,
            "units_valid": len(output.units),
            "evidence_verified": len(output.evidence),
            "cached": cached}


class ExtractionBudgetCounter:
    """Let Core batch extraction under the backend's conservative context cap."""
    def __init__(self, base):
        self.base, self.model = base, base.model

    def count(self, text):
        return self.base.count(text)

    def count_request(self, request):
        counted = (self.base.count_request(request) if hasattr(self.base, "count_request")
                   else self.base.count(str(request.user_data)))
        return max(counted, token_upper_bound(request.user_data))
