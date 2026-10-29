"""Batched, versioned knowledge preparation; persistence is injected by platform."""

from hashlib import sha256
from threading import RLock
from typing import Protocol

from edumind_ai_core.contracts.errors import fail
from edumind_ai_core.contracts.knowledge import EvidenceReference
from edumind_ai_core.contracts.source import SourceChunk
from edumind_ai_core.evidence.linking import EvidenceReferenceValidator
from edumind_ai_core.knowledge.extraction import ExtractionPromptBuilder, KnowledgeExtractionService
from edumind_ai_core.providers.base import LLMRequest, LLMResponse
from edumind_ai_core.v2.contracts import (PreparationInput, PreparationOutput,
                                          V2Evidence, V2KnowledgeUnit)
from edumind_ai_core.v2.provider import ModelProfile, TaskProvider, TokenCounter, check_request_budget


class PreparationRepository(Protocol):
    """Backend adapter must persist atomically with a unique identity/cache key."""

    def load(self, cache_key: str) -> PreparationOutput | None: ...

    def save(self, cache_key: str, output: PreparationOutput) -> PreparationOutput: ...


class MemoryPreparationRepository:
    """Offline adapter only. PostgreSQL implementation belongs to platform."""

    def __init__(self):
        self._items: dict[str, PreparationOutput] = {}
        self._lock = RLock()

    def load(self, cache_key: str) -> PreparationOutput | None:
        with self._lock:
            return self._items.get(cache_key)

    def save(self, cache_key: str, output: PreparationOutput) -> PreparationOutput:
        with self._lock:
            existing = self._items.get(cache_key)
            if existing is not None:
                return existing
            self._items[cache_key] = output
            return output


class _ExtractionProvider:
    def __init__(self, task_provider: TaskProvider):
        self.task_provider = task_provider

    def generate(self, request: LLMRequest) -> LLMResponse:
        return self.task_provider.generate("extraction", request)


class KnowledgePreparer:
    def __init__(self, *, provider: TaskProvider, counter: TokenCounter,
                 profile: ModelProfile, repository: PreparationRepository):
        if profile.task != "extraction" or profile.model != counter.model:
            raise ValueError("Extraction profile/tokenizer mismatch")
        self.provider = provider
        self.counter = counter
        self.profile = profile
        self.repository = repository

    def _batches(self, chunks: tuple[SourceChunk, ...]) -> tuple[tuple[SourceChunk, ...], ...]:
        batches: list[tuple[SourceChunk, ...]] = []
        pending: list[SourceChunk] = []
        builder = ExtractionPromptBuilder()
        for chunk in chunks:
            # The extraction schema caps one response at eight units. Bound the
            # source batch as well, so long documents are not silently reduced
            # to eight units regardless of their size.
            if len(pending) == 8:
                batches.append(tuple(pending))
                pending = []
            trial = (*pending, chunk)
            request = builder.build(trial, topic="document preparation")
            try:
                check_request_budget(request, self.profile, self.counter)
            except Exception as exc:
                # Only an actual context overflow starts a new batch; transport
                # errors remain visible and must not be mistaken for overflow.
                from edumind_ai_core.contracts.errors import AICoreError
                if not isinstance(exc, AICoreError) or exc.error.code != "context_budget_exceeded":
                    raise
                if not pending:
                    raise fail("source_chunk_too_large", "A source chunk exceeds extraction budget", "preparation")
                batches.append(tuple(pending))
                pending = [chunk]
                check_request_budget(builder.build(pending, topic="document preparation"), self.profile, self.counter)
            else:
                pending.append(chunk)
        if pending:
            batches.append(tuple(pending))
        return tuple(batches)

    def prepare(self, request: PreparationInput) -> PreparationOutput:
        if not request.allow_external_processing:
            raise fail("external_processing_not_authorized", "External AI processing requires consent", "preparation")
        if request.identity.extraction_model != self.profile.model:
            raise ValueError("Preparation identity does not match extraction model")
        if request.identity.extraction_prompt_version != ExtractionPromptBuilder.version:
            raise ValueError("Preparation identity does not match extraction prompt")
        cached = self.repository.load(request.identity.cache_key)
        if cached is not None:
            if cached.identity != request.identity:
                raise ValueError("Repository returned incompatible preparation identity")
            return cached
        chunks = tuple(sorted(request.chunks, key=lambda c: (c.chunk_index, c.chunk_id)))
        batches = self._batches(chunks)
        extractor = KnowledgeExtractionService(_ExtractionProvider(self.provider))
        units = []
        evidence: dict[str, EvidenceReference] = {}
        runs = []
        unit_ids: set[str] = set()
        for batch_index, batch in enumerate(batches, 1):
            result = extractor.extract(batch, permission_status={request.identity.document_id: "permitted"},
                                       topic="document preparation")
            runs.append(result.provider_metadata)
            valid = [unit for unit in result.units if unit.validation_status == "valid"]
            refs = {ref.evidence_id: ref for ref in result.evidence}
            # Provider-local IDs often restart at k1/e1 for each batch. Give
            # multi-batch outputs stable document-wide IDs before persistence.
            prefix = f"b{batch_index}-" if len(batches) > 1 else ""
            for unit in valid:
                stable_unit_id = prefix + unit.knowledge_unit_id
                if stable_unit_id in unit_ids:
                    raise fail("duplicate_knowledge_id", "Extraction repeated a knowledge ID", "preparation")
                unit_ids.add(stable_unit_id)
                remapped_ids = []
                for eid in unit.evidence_ids:
                    ref = refs.get(eid)
                    if ref is None:
                        raise fail("missing_evidence", "Knowledge has no source evidence", "preparation")
                    EvidenceReferenceValidator().validate(ref, chunks, document_id=request.identity.document_id)
                    stable_eid = prefix + eid
                    remapped_ids.append(stable_eid)
                    ref = ref.model_copy(update={"evidence_id": stable_eid})
                    if stable_eid in evidence and evidence[stable_eid] != ref:
                        raise fail("duplicate_evidence_id", "Evidence ID has conflicting sources", "preparation")
                    evidence[stable_eid] = ref
                relation = unit.relation
                if relation is not None and relation.evidence_ids:
                    relation = relation.model_copy(update={
                        "evidence_ids": tuple(prefix + eid for eid in relation.evidence_ids)})
                unit = unit.model_copy(update={"knowledge_unit_id": stable_unit_id,
                                               "evidence_ids": tuple(remapped_ids),
                                               "relation": relation,
                                               "pipeline_version": request.identity.pipeline_version})
                units.append(V2KnowledgeUnit(unit=unit,
                           content_sha256=sha256(unit.content.encode("utf-8")).hexdigest()))
        wrapped_evidence = tuple(V2Evidence(reference=ref,
                                 quote_sha256=sha256(ref.quote.encode("utf-8")).hexdigest())
                                 for _, ref in sorted(evidence.items()))
        output = PreparationOutput(identity=request.identity, units=tuple(units),
                                   evidence=wrapped_evidence, provider_runs=tuple(runs),
                                   status="ready" if units else "insufficient_knowledge")
        return self.repository.save(request.identity.cache_key, output)
