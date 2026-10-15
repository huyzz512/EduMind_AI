import json

import numpy as np
import pytest

from edumind_ai_core.contracts.retrieval import VectorRecord
from edumind_ai_core.contracts.source import SourceChunk
from edumind_ai_core.embeddings import FixtureEmbeddingService
from edumind_ai_core.retrieval import LocalVectorStore


def chunk(key="c1", document="doc1", text="machine learning data", page=1):
    return SourceChunk(chunk_id=key, document_id=document, text=text,
                       page_from=page, page_to=page, source_block_ids=(f"{key}-block",))


def store_fixture():
    encoder = FixtureEmbeddingService(512)
    metadata = encoder.get_model_metadata()
    store = LocalVectorStore(metadata)
    records = [VectorRecord(chunk=chunk("b"), concept_ids=("ml",)),
               VectorRecord(chunk=chunk("a"), concept_ids=("ml",)),
               VectorRecord(chunk=chunk("c", "doc2", "linear algebra matrices"), concept_ids=("algebra",))]
    store.add_embeddings(records, encoder.embed_batch([r.chunk.text for r in records]), metadata)
    return encoder, store, records


def test_search_ranking_filters_and_stable_ties():
    encoder, store, records = store_fixture()
    metadata = encoder.get_model_metadata()
    query = encoder.embed_query("machine learning data")
    hits = store.search_similar(query, metadata, top_k=20)
    assert [h.chunk_id for h in hits] == ["a", "b", "c"]
    assert [h.retrieval_rank for h in hits] == [1, 2, 3]
    assert hits[0].similarity_score == pytest.approx(1)
    assert hits[0].page_from == 1 and hits[0].document_id == "doc1"
    assert [r.chunk_id for r in store.filter_by_document(["doc2"])] == ["c"]
    assert [r.chunk_id for r in store.filter_by_concept(["algebra"])] == ["c"]
    assert [h.chunk_id for h in store.search_similar(query, metadata, document_ids=["doc2"])] == ["c"]
    assert store.search_similar(query, metadata, document_ids=[]) == ()
    assert store.search_similar(query, metadata, concept_ids=[]) == ()
    assert store.search_similar(query, metadata, document_ids=["doc2"], concept_ids=["ml"]) == ()
    assert [h.chunk_id for h in store.search_similar(query, metadata, min_similarity=0.9)] == ["a", "b"]


@pytest.mark.parametrize("field,value", [
    ("model_id", "other"), ("model_revision", "other"), ("dimension", 256),
    ("normalized", False), ("metric", "dot"), ("mode", "real_model"),
])
def test_reject_model_identity_mismatch(field, value):
    encoder, store, records = store_fixture()
    metadata = encoder.get_model_metadata()
    mismatch = metadata.model_copy(update={field: value})
    with pytest.raises(ValueError, match="mismatch"):
        store.search_similar(encoder.embed_query("data"), mismatch)
    with pytest.raises(ValueError, match="mismatch"):
        store.add_embeddings([], np.empty((0, 512)), mismatch)


@pytest.mark.parametrize("vector", [np.zeros(512), np.ones(513), np.full(512, np.nan), np.ones(512), np.array(["bad"] * 512)])
def test_reject_bad_query_even_on_empty_store(vector):
    metadata = FixtureEmbeddingService(512).get_model_metadata()
    with pytest.raises(ValueError):
        LocalVectorStore(metadata).search_similar(vector, metadata)


def test_add_validation_is_atomic_and_delete_explicit():
    encoder, store, records = store_fixture()
    metadata = encoder.get_model_metadata()
    with pytest.raises(ValueError, match="already indexed"):
        store.add_embeddings([records[0]], encoder.embed_batch([records[0].chunk.text]), metadata)
    assert len(store) == 3
    with pytest.raises(ValueError):
        store.add_embeddings([VectorRecord(chunk=chunk("new"))], np.ones((1, 3)), metadata)
    assert len(store) == 3
    assert store.delete_embeddings(["b", "b", "missing"]) == 1
    assert len(store) == 2
    assert store.delete_embeddings([]) == 0


def test_json_snapshot_roundtrip_refuses_overwrite_and_tampering(tmp_path):
    encoder, store, records = store_fixture()
    path = tmp_path / "index.json"
    metadata = encoder.get_model_metadata()
    store.save_index(path)
    with pytest.raises(FileExistsError):
        store.save_index(path)
    restored = LocalVectorStore.load_index(path, expected_metadata=metadata)
    query = encoder.embed_query("learning")
    assert restored.search_similar(query, metadata) == store.search_similar(query, metadata)
    payload = json.loads(path.read_text(encoding="utf-8"))
    payload["vectors"][0][0] = 1e100
    path.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(ValueError):
        LocalVectorStore.load_index(path, expected_metadata=metadata)


def test_snapshot_empty_and_wrong_model(tmp_path):
    encoder = FixtureEmbeddingService()
    metadata = encoder.get_model_metadata()
    empty = LocalVectorStore(metadata)
    path = tmp_path / "empty.json"
    empty.save_index(path)
    assert len(LocalVectorStore.load_index(path, expected_metadata=metadata)) == 0
    with pytest.raises(ValueError, match="identity"):
        LocalVectorStore.load_index(path, expected_metadata=metadata.model_copy(update={"model_revision": "wrong"}))


@pytest.mark.parametrize("kwargs", [{"top_k": 0}, {"top_k": True}, {"document_ids": "doc1"},
                                   {"concept_ids": [""]}, {"min_similarity": float("nan")}])
def test_bad_search_options(kwargs):
    encoder, store, records = store_fixture()
    with pytest.raises(ValueError):
        store.search_similar(encoder.embed_query("data"), encoder.get_model_metadata(), **kwargs)


def test_rag_whole_chunk_budget_dedup_and_source_reference():
    from edumind_ai_core.retrieval import RetrievalService, SourceAwareRAGService
    encoder, store, records = store_fixture()
    rag = SourceAwareRAGService(RetrievalService(encoder, store))
    context = rag.retrieve("machine learning data", allowed_document_ids=["doc1"], token_budget=3)
    assert context.status == "ready"
    assert context.token_count == 3
    assert len(context.passages) == 1  # same text/chunk duplicate removed
    reference = context.evidence_references[0]
    assert reference.quote == context.passages[0].text
    assert reference.document_id == "doc1"
    assert reference.claim_status == "uncertain_claim"
    assert "duplicate_passage_discarded" in context.warnings
    assert rag.retrieve("data", allowed_document_ids=[], token_budget=100).status == "insufficient_context"
    assert rag.retrieve("data", allowed_document_ids=["doc1"], document_ids=["doc2"]).passages == ()
    assert rag.retrieve("data", allowed_document_ids=["doc1"], token_budget=0).passages == ()
    assert rag.retrieve("data", allowed_document_ids=["doc1"], min_similarity=1.1).passages == ()


def test_context_rechecks_store_scope_and_preserves_multpage_mapping():
    from edumind_ai_core.contracts.retrieval import RetrievalHit, RetrievalResult
    from edumind_ai_core.contracts.source import SourceSpan
    from edumind_ai_core.retrieval import ContextBuilder
    metadata = FixtureEmbeddingService().get_model_metadata()
    source = SourceChunk(chunk_id="multi", document_id="doc2", text="first second",
                         page_from=1, page_to=2, source_block_ids=("b1", "b2"), source_spans=(
                             SourceSpan(block_id="b1", page_number=1, chunk_start=0, chunk_end=5,
                                        raw_start=0, raw_end=5),
                             SourceSpan(block_id="b2", page_number=2, chunk_start=6, chunk_end=12,
                                        raw_start=20, raw_end=26)))
    hit = RetrievalHit(chunk=source, similarity_score=1.0, retrieval_rank=1, embedding_metadata=metadata)
    result = RetrievalResult(query_id="q", query="first", status="ready", results=(hit,),
                             embedding_metadata=metadata, latency_ms=0.0)
    builder = ContextBuilder()
    assert builder.build(result, allowed_document_ids=["doc1"]).status == "insufficient_context"
    actual = builder.build(result, allowed_document_ids=["doc2"])
    reference = actual.evidence_references[0]
    assert reference.page_from == 1 and reference.page_to == 2
    assert reference.source_spans == source.source_spans
    assert actual.model_dump(mode="json")["evidence_references"][0]["source_chunk_id"] == "multi"


def test_retrieval_index_chunks_and_empty_query_rejected():
    from edumind_ai_core.retrieval import RetrievalService
    encoder = FixtureEmbeddingService()
    store = LocalVectorStore(encoder.get_model_metadata())
    service = RetrievalService(encoder, store)
    service.index_chunks([chunk()], concepts_by_chunk={"c1": ["ml"]})
    assert service.retrieve("data", concept_ids=["ml"]).results[0].chunk_id == "c1"
    assert service.retrieve("unrelated", min_similarity=1.1).status == "insufficient_context"
    with pytest.raises(ValueError):
        service.retrieve(" ")
