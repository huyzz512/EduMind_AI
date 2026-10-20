"""Consent + fixture exclusion tests: no real model, no user PDFs sent to AI."""
from types import SimpleNamespace
import pytest
from fastapi import HTTPException
from pydantic import ValidationError
from app.api.v1.endpoints.retrieval import _check_cited_chunks, _ProviderAnswer, answer_from_document
from app.core.config import Settings
from app.schemas.retrieval import AnswerRequest


def test_qa_requires_external_processing_permission():
    data = AnswerRequest(query="Mô tả thuật toán", document_ids=["doc-1"])
    with pytest.raises(HTTPException) as exc:
        answer_from_document(data, user=None, db=None, settings=Settings(_env_file=None))
    assert exc.value.status_code == 403


def test_qa_rejects_fixture_mode_even_with_consent():
    data = AnswerRequest(query="Mô tả thuật toán", document_ids=["doc-1"], allow_external_processing=True)
    settings = Settings(_env_file=None, llm_mode="fixture_test", embedding_mode="fixture_test")
    with pytest.raises(HTTPException) as exc:
        answer_from_document(data, user=None, db=None, settings=settings)
    assert exc.value.status_code == 503


def test_llm_citations_are_verified_against_actual_retrieval_hits():
    hit = SimpleNamespace(chunk_id="chunk-a", page_from=3, page_to=4)
    context = SimpleNamespace(passages=[hit])
    refs = _check_cited_chunks(_ProviderAnswer(answer="Câu trả lời", cited_chunk_ids=["chunk-a"]), context)
    assert len(refs) == 1 and refs[0].page_from == 3
    with pytest.raises(HTTPException) as exc:
        _check_cited_chunks(_ProviderAnswer(answer="Sai nguồn", cited_chunk_ids=["chunk-fake"]), context)
    assert exc.value.status_code == 502
