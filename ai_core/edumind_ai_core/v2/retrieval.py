"""Hybrid dense/lexical retrieval with explicit SQL ACL adapter boundary."""

import math
import re
import unicodedata
from collections import Counter
from collections.abc import Mapping, Sequence
from hashlib import sha256
from typing import Annotated, Literal, Protocol

from pydantic import Field, model_validator

from edumind_ai_core.contracts.base import ContractModel, Identifier, NonEmptyStr
from edumind_ai_core.contracts.retrieval import RetrievalHit
from edumind_ai_core.contracts.source import SourceChunk
from edumind_ai_core.v2.provider import TokenCounter


class ScopedDenseSearcher(Protocol):
    """Platform must apply owner/document scope in SQL before returning hits."""

    embedding_revision: str

    def search(self, query: str, *, authorized_document_ids: Sequence[str], limit: int) -> Sequence[RetrievalHit]: ...


class ScopedLexicalSearcher(Protocol):
    """Platform PostgreSQL FTS adapter must apply the same SQL ACL scope."""

    lexical_revision: str

    def search(self, query: str, *, authorized_document_ids: Sequence[str], limit: int) -> Sequence[RetrievalHit]: ...


class CrossEncoderReranker(Protocol):
    revision: str

    def score(self, query: str, hits: Sequence[RetrievalHit]) -> Sequence[float]: ...


class LocalFlagReranker:
    """Local cross encoder loaded once by a worker; no network or fallback.

    Install FlagEmbedding explicitly and provide a pinned local model directory.
    """

    def __init__(self, model_path: str, *, revision: str, use_fp16: bool = False):
        from pathlib import Path

        if not Path(model_path).is_dir():
            raise FileNotFoundError("Local reranker directory does not exist")
        try:
            from FlagEmbedding import FlagReranker
        except ImportError as exc:
            raise RuntimeError("FlagEmbedding reranker dependency is unavailable") from exc
        self._model = FlagReranker(model_path, use_fp16=use_fp16)
        self.revision = revision

    def score(self, query: str, hits: Sequence[RetrievalHit]) -> Sequence[float]:
        if not hits:
            return ()
        values = self._model.compute_score([[query, hit.text] for hit in hits], normalize=True)
        if isinstance(values, (int, float)):
            values = [values]
        return tuple(float(value) for value in values)


def reciprocal_rank_fusion(dense: Sequence[RetrievalHit], lexical: Sequence[RetrievalHit],
                           *, k: int = 60) -> tuple[tuple[RetrievalHit, float], ...]:
    if k < 1:
        raise ValueError("RRF k must be positive")
    scores: dict[str, float] = {}
    hits: dict[str, RetrievalHit] = {}
    for result in (dense, lexical):
        seen: set[str] = set()
        for rank, hit in enumerate(result, 1):
            if hit.chunk_id in seen:
                raise ValueError("Duplicate chunk in a retrieval source")
            seen.add(hit.chunk_id)
            hits.setdefault(hit.chunk_id, hit)
            scores[hit.chunk_id] = scores.get(hit.chunk_id, 0.0) + 1.0 / (k + rank)
    return tuple((hits[cid], score) for cid, score in
                 sorted(scores.items(), key=lambda pair: (-pair[1], pair[0])))


class RankedPassage(ContractModel):
    hit: RetrievalHit
    fusion_score: Annotated[float, Field(ge=0, allow_inf_nan=False)]
    rerank_score: Annotated[float, Field(allow_inf_nan=False)]
    rank: Annotated[int, Field(strict=True, gt=0)]


class HybridContext(ContractModel):
    contract_version: Literal["2.0.0"] = "2.0.0"
    query: NonEmptyStr
    task: Literal["qa", "summary", "flashcard", "mcq", "mindmap"]
    passages: tuple[RankedPassage, ...]
    # Private evaluation input, before cutoff/diversity/token selection. Older
    # contexts cannot be used to calibrate a censored candidate distribution.
    candidates: Annotated[tuple[RankedPassage, ...], Field(max_length=40)] = ()
    candidate_pool_complete: bool = False
    status: Literal["ready", "insufficient_context"]
    token_count: Annotated[int, Field(strict=True, ge=0)]
    tokenizer_model: NonEmptyStr
    embedding_revision: NonEmptyStr
    lexical_revision: NonEmptyStr
    reranker_revision: NonEmptyStr
    source_revision: NonEmptyStr
    warnings: tuple[NonEmptyStr, ...] = ()

    @model_validator(mode="after")
    def check_passages(self) -> "HybridContext":
        if (self.status == "ready") != bool(self.passages):
            raise ValueError("Context status disagrees with passages")
        if [p.rank for p in self.passages] != list(range(1, len(self.passages) + 1)):
            raise ValueError("Passage ranks must be consecutive")
        if len({p.hit.chunk_id for p in self.passages}) != len(self.passages):
            raise ValueError("Duplicate context chunks")
        if [p.rank for p in self.candidates] != list(range(1, len(self.candidates)+1)):
            raise ValueError("Candidate ranks must be consecutive")
        by_id = {p.hit.chunk_id: p for p in self.candidates}
        if len(by_id) != len(self.candidates):
            raise ValueError("Duplicate candidate chunks")
        if self.candidate_pool_complete and any(
            p.hit.chunk_id not in by_id or p.hit != by_id[p.hit.chunk_id].hit
            or p.rerank_score != by_id[p.hit.chunk_id].rerank_score
            for p in self.passages):
            raise ValueError("Selected passages do not match full candidate pool")
        return self


def _normalized(text: str) -> str:
    return " ".join(unicodedata.normalize("NFC", text).casefold().split())


def _chapter(hit: RetrievalHit) -> str:
    return _normalized(hit.chunk.section or hit.chunk.heading or f"page-{hit.page_from}")


class HybridRetriever:
    def __init__(self, dense: ScopedDenseSearcher, lexical: ScopedLexicalSearcher,
                 reranker: CrossEncoderReranker, counter: TokenCounter):
        self.dense = dense
        self.lexical = lexical
        self.reranker = reranker
        self.counter = counter
        self._cache: dict[str, HybridContext] = {}

    def invalidate(self) -> None:
        self._cache.clear()

    def retrieve(self, query: str, *, authorized_document_ids: Sequence[str],
                 task: Literal["qa", "summary", "flashcard", "mcq", "mindmap"] = "qa",
                 top_k: int = 10, token_budget: int = 6000,
                 min_relevance: float | None = None, source_revision: str) -> HybridContext:
        if not query.strip() or not source_revision.strip() or not authorized_document_ids or any(not d.strip() for d in authorized_document_ids):
            raise ValueError("Query and explicit authorized document IDs are required")
        if not 1 <= top_k <= 10 or token_budget < 1:
            raise ValueError("Invalid top_k or token budget")
        if min_relevance is not None and not math.isfinite(min_relevance):
            raise ValueError("Relevance threshold must be finite")
        scope = tuple(sorted(set(authorized_document_ids)))
        identity = (query, task, scope, top_k, token_budget, min_relevance,
                    self.dense.embedding_revision, self.lexical.lexical_revision,
                    self.reranker.revision, self.counter.model, source_revision)
        key = sha256(repr(identity).encode("utf-8")).hexdigest()
        if key in self._cache:
            return self._cache[key]
        dense = tuple(self.dense.search(query, authorized_document_ids=scope, limit=20))
        lexical = tuple(self.lexical.search(query, authorized_document_ids=scope, limit=20))
        if len(dense) > 20 or len(lexical) > 20:
            raise ValueError("Adapter exceeded top-20 contract")
        if any(hit.document_id not in scope for hit in (*dense, *lexical)):
            raise ValueError("Adapter returned an unauthorized document; verify SQL ACL")
        fused = reciprocal_rank_fusion(dense, lexical)
        hits = [hit for hit, _ in fused]
        try:
            reranked = tuple(self.reranker.score(query, hits))
        except (RuntimeError, OSError):
            from edumind_ai_core.contracts.errors import fail
            raise fail("reranker_unavailable", "Cross encoder reranker is unavailable", "retrieval", retryable=True) from None
        if len(reranked) != len(hits) or any(not math.isfinite(score) for score in reranked):
            raise ValueError("Reranker returned invalid scores")
        all_ranked = sorted(((hit, fusion, score) for (hit, fusion), score in zip(fused, reranked)),
                        key=lambda row: (-row[2], -row[1], row[0].chunk_id))
        ranked = [row for row in all_ranked if min_relevance is None or row[2] >= min_relevance]
        warnings: list[str] = []
        if not ranked:
            warnings.append("no_relevant_source")
        # Preserve rank quality while preventing one chapter from filling the context.
        chapter_counts: Counter[str] = Counter()
        selected: list[tuple[RetrievalHit, float, float]] = []
        seen_text: set[str] = set()
        used = 0
        candidates = list(ranked)
        while candidates and len(selected) < top_k:
            available = [(i, row) for i, row in enumerate(candidates)
                         if _normalized(row[0].text) not in seen_text]
            if not available:
                warnings.append("duplicate_passages_discarded")
                break
            i, row = min(available, key=lambda pair: (chapter_counts[_chapter(pair[1][0])], pair[0]))
            candidates.pop(i)
            text_key = _normalized(row[0].text)
            trial_text = "\n\n".join([*(item[0].text for item in selected), row[0].text])
            trial_tokens = self.counter.count(trial_text)
            if trial_tokens > token_budget:
                warnings.append("passage_exceeds_budget")
                continue
            selected.append(row)
            seen_text.add(text_key)
            chapter_counts[_chapter(row[0])] += 1
            used = trial_tokens
        if selected and not any(hit.evidence_ids for hit, _, _ in selected):
            warnings.append("no_prelinked_evidence")
        if len(selected) < min(top_k, len(ranked)):
            warnings.append("limited_context")
        context = HybridContext(query=query, task=task,
                                candidates=tuple(RankedPassage(hit=hit, fusion_score=fusion,
                                    rerank_score=score, rank=i) for i,(hit,fusion,score) in enumerate(all_ranked,1)),
                                candidate_pool_complete=True,
                                passages=tuple(RankedPassage(hit=hit, fusion_score=fusion,
                                                               rerank_score=score, rank=i)
                                               for i, (hit, fusion, score) in enumerate(selected, 1)),
                                status="ready" if selected else "insufficient_context",
                                token_count=used, tokenizer_model=self.counter.model,
                                embedding_revision=self.dense.embedding_revision,
                                lexical_revision=self.lexical.lexical_revision,
                                reranker_revision=self.reranker.revision,
                                source_revision=source_revision,
                                warnings=tuple(dict.fromkeys(warnings)))
        self._cache[key] = context
        return context


def chapter_groups(chunks: Sequence[SourceChunk], *, authorized_document_ids: Sequence[str]) -> dict[str, tuple[SourceChunk, ...]]:
    """Full-document coverage input for hierarchical summary, never top-k search."""
    scope = set(authorized_document_ids)
    if not scope:
        raise ValueError("Authorized scope is required")
    grouped: dict[str, list[SourceChunk]] = {}
    for chunk in sorted(chunks, key=lambda item: (item.document_id, item.chunk_index, item.page_from)):
        if chunk.document_id not in scope:
            raise ValueError("Chunk outside authorized document scope")
        name = chunk.section or chunk.heading or f"Page {chunk.page_from}"
        grouped.setdefault(name, []).append(chunk)
    return {name: tuple(items) for name, items in grouped.items()}


class InMemoryLexicalSearcher:
    """Offline BM25 for AI Core tests; production must supply SQL-scoped FTS."""

    def __init__(self, hits: Sequence[RetrievalHit], *, revision: str = "bm25-test-v1"):
        self.hits = tuple(hits)
        self.lexical_revision = revision

    def search(self, query: str, *, authorized_document_ids: Sequence[str], limit: int) -> Sequence[RetrievalHit]:
        allowed = set(authorized_document_ids)
        corpus = [hit for hit in self.hits if hit.document_id in allowed]
        if not corpus:
            return ()
        tokens = lambda text: re.findall(r"\w+", _normalized(text))
        q_terms = set(tokens(query))
        docs = [tokens(hit.text) for hit in corpus]
        average = sum(map(len, docs)) / len(docs)
        df = Counter(term for terms in docs for term in set(terms))
        scored = []
        for hit, terms in zip(corpus, docs):
            freq = Counter(terms)
            score = sum(math.log(1 + (len(docs) - df[term] + .5) / (df[term] + .5))
                        * freq[term] * 2.2 / (freq[term] + 1.2 * (.25 + .75 * len(terms) / average))
                        for term in q_terms if freq[term])
            if score > 0:
                scored.append((hit, score))
        return tuple(hit for hit, _ in sorted(scored, key=lambda row: (-row[1], row[0].chunk_id))[:limit])
