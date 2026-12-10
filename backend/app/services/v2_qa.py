"""Owner/revision-scoped QA retrieval. Models load locally, once per worker."""
from functools import lru_cache
from time import perf_counter
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from edumind_ai_core.contracts.errors import fail
from edumind_ai_core.embeddings.service import validate_vectors
from edumind_ai_core.v2.local_reranker import LocalCrossEncoderReranker, verify_reranker_snapshot
from edumind_ai_core.v2.retrieval import HybridRetriever
from app.services.embedding_provider import get_embedding_service
from app.services.context_budget import budget_hybrid
from app.services.v2_retrieval_acl import PGScopedDenseSearcher, PGScopedLexicalSearcher
from app.db.models import Document, SourceChunk
from app.db.models.chunk_embedding import ChunkEmbedding


def qa_configuration_ready(settings) -> bool:
    if not (settings.ai_v2_qa_enabled and settings.ai_v2_generation_enabled
            and settings.ai_v2_queue_enabled and settings.embedding_mode == "real_model"
            and settings.bge_model_path and settings.bge_model_revision
            and settings.qa_reranker_model_path and settings.qa_reranker_revision):
        return False
    try:
        verify_reranker_snapshot(settings.qa_reranker_model_path, settings.qa_reranker_revision)
        return True
    except (ValueError, OSError, TypeError, KeyError):
        return False


@lru_cache(maxsize=1)
def _reranker(path, revision, device, batch_size, max_length):
    return LocalCrossEncoderReranker(path, revision=revision, device=device,
                                    batch_size=batch_size, max_length=max_length)


def warm_qa_models(settings):
    if not qa_configuration_ready(settings):
        raise fail("qa_not_ready", "QA preview configuration is unavailable", "retrieval")
    try:
        import torch
        torch.set_num_threads(settings.qa_cpu_threads)
        reranker = _reranker(str(settings.qa_reranker_model_path.resolve()),
            settings.qa_reranker_revision, settings.qa_reranker_device,
            settings.qa_reranker_batch_size, settings.qa_reranker_max_length)
        embedding = get_embedding_service(settings)
        return embedding, reranker
    except Exception:
        # No local paths, credentials or library exception text in public errors.
        raise fail("reranker_unavailable", "Local QA models are unavailable", "retrieval") from None


def ensure_qa_index(db, document, chunks, embedding, store):
    """Add only missing, current, owned source vectors; concurrent inserts are harmless."""
    if db.get_bind().dialect.name != "postgresql":
        raise fail("qa_index_unavailable", "QA indexing requires PostgreSQL", "retrieval")
    ids = tuple(chunk.chunk_id for chunk in chunks)
    permitted = set(db.scalars(select(SourceChunk.id).join(Document).where(
        Document.owner_id == document.owner_id, Document.id == document.id,
        Document.sha256 == document.sha256, SourceChunk.id.in_(ids))).all())
    if permitted != set(ids):
        raise fail("unauthorized_qa_source", "QA source revision changed", "retrieval")
    existing = set(db.scalars(select(ChunkEmbedding.chunk_id).where(
        ChunkEmbedding.index_key == store.index_key, ChunkEmbedding.chunk_id.in_(ids))).all())
    missing = [chunk for chunk in chunks if chunk.chunk_id not in existing]
    metadata = store.metadata
    for start in range(0, len(missing), 2):
        batch = missing[start:start+2]
        vectors = validate_vectors(embedding.embed_batch([chunk.text for chunk in batch]),len(batch),metadata)
        for chunk, vector in zip(batch,vectors):
            db.execute(insert(ChunkEmbedding).values(chunk_id=chunk.chunk_id,index_key=store.index_key,
                metadata_json=metadata.model_dump(mode="json"),embedding=vector.tolist())
                .on_conflict_do_nothing(index_elements=[ChunkEmbedding.chunk_id,ChunkEmbedding.index_key]))
    return len(missing)


def retrieve_qa(db, document, request, settings, chunks, counter, *, retriever=None):
    started = perf_counter()
    indexed = 0
    index_key = None
    if retriever is None:
        embedding, reranker = warm_qa_models(settings)
        scope = dict(owner_id=document.owner_id, source_revision=document.sha256,
                     source_chunk_ids=tuple(chunk.chunk_id for chunk in chunks))
        dense = PGScopedDenseSearcher(db, embedding=embedding, **scope)
        index_key = dense.store.index_key
        indexed = ensure_qa_index(db, document, chunks, embedding, dense.store)
        lexical = PGScopedLexicalSearcher(db, metadata=dense.metadata, **scope)
        retriever = HybridRetriever(dense, lexical, reranker, counter)
    context = retriever.retrieve(request.query, authorized_document_ids=(document.id,),
        task="qa", top_k=settings.ai_v2_qa_top_k, token_budget=min(settings.ai_v2_qa_token_budget, settings.max_context_tokens),
        min_relevance=settings.ai_v2_qa_min_relevance, source_revision=document.sha256)
    context = budget_hybrid(context, settings.max_context_tokens, counter)
    # Metadata only: never persist a second copy of question or private source text.
    trace = {key: getattr(context, key) for key in ("status", "token_count", "tokenizer_model",
        "embedding_revision", "lexical_revision", "reranker_revision", "source_revision")}
    trace.update(warnings=list(context.warnings), indexed_chunks=indexed,
        trace_version="qa-retrieval-2", algorithm_version="rrf60-diversity-v1",
        embedding_index_key=index_key, score_transform="sigmoid",
        source_chunk_hashes={chunk.chunk_id:chunk.content_sha256 for chunk in chunks},
        candidate_pool_complete=context.candidate_pool_complete,
        candidates=[dict(chunk_id=p.hit.chunk_id,rank=p.rank,rerank_score=p.rerank_score,
                         fusion_score=p.fusion_score) for p in context.candidates],
        latency_ms=max(0, (perf_counter()-started)*1000),
        passages=[dict(chunk_id=p.hit.chunk_id, rank=p.rank, rerank_score=p.rerank_score,
                       fusion_score=p.fusion_score) for p in context.passages],
        min_relevance=settings.ai_v2_qa_min_relevance, top_k=settings.ai_v2_qa_top_k,
        token_budget=min(settings.ai_v2_qa_token_budget, settings.max_context_tokens))
    return context, trace
