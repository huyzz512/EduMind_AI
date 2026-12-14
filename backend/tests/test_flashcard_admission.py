"""Prevent question-as-answer cards without changing Core gate/evidence policy."""
import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session
from test_learning import sample, body, index
from app.db.models import LearningArtifact, Document, SourceChunk
from app.schemas.learning import GenerateLearningRequest
from app.services.flashcard_admission import has_distinct_flashcard_answer
from app.services.artifact_cache import accepted_context_cache
from app.services.retrieval_pg import chunk_from_db


@pytest.mark.parametrize("front,back,expected", [
    ("Em hãy đặt một bài toán với 7 × 4.", "Em hãy đặt một bài toán với 7 × 4.", False),
    ("PHÉP NHÂN?", "Phép nhân!", False),
    ("Bảng nhân từ 6 đến 10 là gì?", "Bảng nhân từ 6 đến 10", False),
    ("Thuật ngữ này nghĩa là gì?", "Thuật ngữ này", False),
    ("Câu hỏi\n hai dòng?", "Câu hỏi hai dòng", False),
    ("", "Có đáp án", False),
    ("2 × 3 bằng bao nhiêu?", "2 × 3 = 6", True),
    ("Một hộp có 6 bút. Bốn hộp có bao nhiêu?", "24 chiếc bút chì.", True),
])
def test_distinct_answer_admission(front, back, expected):
    assert has_distinct_flashcard_answer(front, back) is expected


def test_repeated_answer_is_not_persisted_or_returned_as_accepted(sample, monkeypatch):
    from app.services import learning
    client, engine, _, alice, _, doc, _ = sample
    index(client, doc, alice)
    original = learning.GENERATOR_BY_TYPE["flashcard"]
    class RepeatedCard:
        def __init__(self, llm):
            self.generator = original(llm)
        def generate(self, *args, **kwargs):
            generated = self.generator.generate(*args, **kwargs)
            payload = generated.candidate.payload.model_copy(update={"back": generated.candidate.payload.front})
            return generated.model_copy(update={"candidate": generated.candidate.model_copy(update={"payload": payload})})
    monkeypatch.setitem(learning.GENERATOR_BY_TYPE, "flashcard", RepeatedCard)
    response = client.post(f"/api/v1/learning/documents/{doc}/generate", headers=alice, json=body("flashcard"))
    assert response.status_code == 422
    assert response.json()["detail"] == "AI processing failed: flashcard_answer_repeats_question"
    with Session(engine) as db:
        assert db.scalar(select(LearningArtifact).where(LearningArtifact.document_id == doc)) is None


def test_legacy_question_as_answer_is_not_a_reusable_accepted_cache(sample):
    client, engine, settings, alice, _, doc, _ = sample
    index(client, doc, alice)
    request = GenerateLearningRequest(**body("flashcard"))
    response = client.post(f"/api/v1/learning/documents/{doc}/generate", headers=alice, json=body("flashcard"))
    assert response.status_code == 200
    with Session(engine) as db:
        row = db.get(LearningArtifact, response.json()["id"])
        row.validation_status = "accepted"
        row.quality_json = {**row.quality_json, "validation_status": "accepted"}
        db.commit()
        chunks = tuple(chunk_from_db(chunk) for chunk in db.scalars(select(SourceChunk).where(SourceChunk.document_id == doc)).all())
        document = db.get(Document, doc)
        assert accepted_context_cache(db, document, request, chunks, settings, row.context_hash) is row
        candidate = {**row.candidate_json, "payload": {**row.candidate_json["payload"], "back": row.candidate_json["payload"]["front"]}}
        row.candidate_json = candidate
        db.commit()
        assert accepted_context_cache(db, document, request, chunks, settings, row.context_hash) is None


def test_v2_transport_blocks_repeated_answers_before_publication_without_rewriting_claims():
    import json
    from types import SimpleNamespace
    from unittest.mock import Mock
    from test_token_optimization import chunks_and_prepared, compact_request
    from app.services.compact_prompt import CompactTaskProvider
    from edumind_ai_core.providers.base import LLMResponse, ProviderMetadata
    from edumind_ai_core.contracts.errors import AICoreError
    chunks, prepared = chunks_and_prepared()
    request = compact_request(prepared).model_copy(update={"task": "v2_flashcard"})
    response = LLMResponse(text=json.dumps({"claims": [], "items": [{"front": "Bảng nhân là gì?", "back": "Bảng nhân"}]}),
        metadata=ProviderMetadata(model="offline", mode="fixture_test", prompt_version="test", latency_ms=1))
    provider = SimpleNamespace(generate=Mock(return_value=response), runs=[])
    with pytest.raises(AICoreError) as caught:
        CompactTaskProvider(provider, prepared, chunks, 3000).generate("flashcard", request)
    assert caught.value.error.code == "flashcard_answer_repeats_question"
    assert caught.value.error.retryable is False
    assert "front" not in caught.value.error.model_dump()
    assert has_distinct_flashcard_answer("3.5", "35")
    assert has_distinct_flashcard_answer("1 + 2", "1 - 2")
