"""Scoped retrieval and whole-passage context construction with source references."""

from hashlib import sha256
from time import perf_counter
from typing import Sequence
import unicodedata

from edumind_ai_core.chunking.tokenizer import count_tokens
from edumind_ai_core.contracts.knowledge import EvidenceReference
from edumind_ai_core.contracts.retrieval import RAGContext, RetrievalHit, RetrievalResult, VectorRecord
from edumind_ai_core.contracts.source import SourceChunk
from edumind_ai_core.embeddings.service import EmbeddingServiceProtocol
from edumind_ai_core.evidence.linking import EvidenceReferenceValidator, SourceSpanValidator
from edumind_ai_core.retrieval.store import VectorStoreProtocol, _filter_values


class SimilaritySearch:
    def __init__(self, store: VectorStoreProtocol):
        self.store = store

    def search(self, vector, metadata, **kwargs) -> tuple[RetrievalHit, ...]:
        return self.store.search_similar(vector, metadata, **kwargs)


class RetrievalService:
    def __init__(self, embedding: EmbeddingServiceProtocol, store: VectorStoreProtocol):
        self.embedding = embedding
        self.store = store

    def index_chunks(
        self, chunks: Sequence[SourceChunk], *,
        concepts_by_chunk: dict[str, Sequence[str]] | None = None,
        evidence_by_chunk: dict[str, Sequence[str]] | None = None,
    ) -> None:
        records = [VectorRecord(
            chunk=chunk, concept_ids=tuple((concepts_by_chunk or {}).get(chunk.chunk_id, ())),
            evidence_ids=tuple((evidence_by_chunk or {}).get(chunk.chunk_id, ())),
        ) for chunk in chunks]
        self.store.add_embeddings(
            records, self.embedding.embed_batch([chunk.text for chunk in chunks]),
            self.embedding.get_model_metadata(),
        )

    def retrieve(
        self, query: str, *, query_id: str | None = None, top_k: int = 5,
        document_ids: Sequence[str] | None = None, concept_ids: Sequence[str] | None = None,
        min_similarity: float | None = None,
    ) -> RetrievalResult:
        start = perf_counter()
        vector = self.embedding.embed_query(query)
        metadata = self.embedding.get_model_metadata()
        hits = self.store.search_similar(
            vector, metadata, top_k=top_k, document_ids=document_ids,
            concept_ids=concept_ids, min_similarity=min_similarity,
        )
        stable_id = query_id or "query-" + sha256(query.encode("utf-8")).hexdigest()[:24]
        return RetrievalResult(
            query_id=stable_id, query=query, status="ready" if hits else "insufficient_context",
            results=hits, embedding_metadata=metadata, latency_ms=(perf_counter() - start) * 1000,
            warnings=() if hits else ("no_matching_source",),
        )


class EvidenceSelector:
    """Select validated references or derive real source quotes, never claim support."""

    def select(
        self, passages: Sequence[RetrievalHit], evidence: Sequence[EvidenceReference] = (),
    ) -> tuple[EvidenceReference, ...]:
        chunks = [hit.chunk for hit in passages]
        selected = []
        seen = set()
        supplied_ids = [reference.evidence_id for reference in evidence]
        if len(supplied_ids) != len(set(supplied_ids)):
            raise ValueError("Supplied evidence IDs must be unique")
        for hit in passages:
            references = [ref for ref in evidence if ref.source_chunk_id == hit.chunk_id]
            for reference in references:
                EvidenceReferenceValidator().validate(reference, chunks, document_id=hit.document_id)
                if reference.evidence_id not in seen:
                    selected.append(reference)
                    seen.add(reference.evidence_id)
            if not references:
                chunk = hit.chunk
                spans = SourceSpanValidator.slice_source_spans(chunk, 0, len(chunk.text))
                identity = f"{chunk.document_id}:{chunk.chunk_id}:{chunk.content_sha256}:0:{len(chunk.text)}"
                reference = EvidenceReference(
                    evidence_id="source-" + sha256(identity.encode("utf-8")).hexdigest()[:32],
                    document_id=chunk.document_id, source_chunk_id=chunk.chunk_id, quote=chunk.text,
                    chunk_start=0, chunk_end=len(chunk.text), source_spans=spans,
                    page_from=min(span.page_number for span in spans) if spans else chunk.page_from,
                    page_to=max(span.page_number for span in spans) if spans else chunk.page_to,
                    reference_status="valid_reference", claim_status="uncertain_claim",
                    relevance="uncertain_evidence", support_method="not_evaluated",
                )
                EvidenceReferenceValidator().validate(reference, chunks)
                selected.append(reference)
        return tuple(selected)


class ContextBuilder:
    """Wholly include passages within whitespace-v1 budget; no silent truncation.

    This counts passage text only. A generator must reserve its instruction/output
    budget separately and measure actual provider tokens before sending a request.
    Deduplication stays within each document so provenance across documents is kept.
    Caller-supplied authorized document scope is rechecked on untrusted store hits.
    """

    def build(
        self, retrieval: RetrievalResult, *, allowed_document_ids: Sequence[str],
        token_budget: int = 1024, concept_ids: Sequence[str] | None = None,
        evidence: Sequence[EvidenceReference] = (),
    ) -> RAGContext:
        if type(token_budget) is not int or token_budget < 0:
            raise ValueError("token_budget must be a nonnegative integer")
        allowed = _filter_values(allowed_document_ids)
        if allowed is None:
            raise ValueError("Explicit authorized document scope is required")
        concepts = _filter_values(concept_ids)
        passages = []
        seen = set()
        used = 0
        warnings = []
        for hit in retrieval.results:
            if hit.document_id not in allowed or (concepts is not None and not concepts.intersection(hit.concept_ids)):
                warnings.append("out_of_scope_hit_discarded")
                continue
            key = (hit.document_id, " ".join(unicodedata.normalize("NFC", hit.text).split()))
            if key in seen:
                warnings.append("duplicate_passage_discarded")
                continue
            count = count_tokens(hit.text)
            if used + count > token_budget:
                warnings.append("passage_exceeds_remaining_budget")
                continue
            seen.add(key)
            passages.append(hit)
            used += count
        if not passages:
            warnings.append("no_authorized_context_within_budget")
        references = EvidenceSelector().select(passages, evidence)
        return RAGContext(
            query_id=retrieval.query_id, query=retrieval.query,
            status="ready" if passages else "insufficient_context", passages=tuple(passages),
            evidence_references=references, token_count=used, embedding_metadata=retrieval.embedding_metadata,
            warnings=tuple(dict.fromkeys(warnings)),
        )


class SourceAwareRAGService:
    def __init__(self, retrieval: RetrievalService, context_builder: ContextBuilder | None = None):
        self.retrieval = retrieval
        self.context_builder = context_builder or ContextBuilder()

    def retrieve(
        self, query: str, *, allowed_document_ids: Sequence[str],
        document_ids: Sequence[str] | None = None, concept_ids: Sequence[str] | None = None,
        top_k: int = 5, token_budget: int = 1024,
        min_similarity: float | None = None, evidence: Sequence[EvidenceReference] = (),
    ) -> RAGContext:
        authorized = _filter_values(allowed_document_ids)
        requested = _filter_values(document_ids)
        if authorized is None:
            raise ValueError("Explicit authorized document scope is required")
        effective = authorized if requested is None else authorized.intersection(requested)
        result = self.retrieval.retrieve(
            query, document_ids=sorted(effective), concept_ids=concept_ids,
            top_k=top_k, min_similarity=min_similarity,
        )
        return self.context_builder.build(
            result, allowed_document_ids=sorted(effective), concept_ids=concept_ids,
            token_budget=token_budget, evidence=evidence,
        )
