from types import SimpleNamespace as Obj
import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session
from test_learning import sample, body, index
from app.services.mcq_objectives import select_mcq_objective
from edumind_ai_core.contracts.errors import AICoreError


def unit(uid, content, concept="Phép nhân", **kwargs):
    return Obj(knowledge_unit_id=uid, concept_id="concept-"+uid, concept_name=concept,
               content=content, validation_status=kwargs.get("status", "valid"), evidence_ids=("ev1",))


def test_plan_omits_unanswered_tasks_and_headings_without_rewriting_sources():
    facts = [unit("question", "Có bao nhiêu chiếc bút?"), unit("task", "Em hãy tự đặt một bài toán."),
             unit("heading", "Phép nhân"), unit("fact", "Một số nhân với 0 bằng 0.")]
    ref = Obj(evidence_id="ev1")
    selected, refs, scope = select_mcq_objective(facts, [ref], [], [], 0)
    assert selected == (facts[-1],) and selected[0] is facts[-1]
    assert refs == (ref,) and refs[0] is ref
    assert scope == {"kind": "knowledge_unit", "knowledge_unit_id": "fact", "concept_id": "concept-fact"}
    assert facts[0].content == "Có bao nhiêu chiếc bút?"


def test_plan_prefers_unused_objectives_and_keeps_variations_bounded():
    facts = [unit("a", "A là một kiến thức có nguồn."), unit("b", "B là một kiến thức có nguồn."), unit("c", "C là một kiến thức có nguồn.")]
    refs = [Obj(evidence_id="ev1")]
    prior = [Obj(knowledge_unit_ids=("a",))]
    assert select_mcq_objective(facts, refs, [], prior, 0)[0][0] is facts[1]
    assert select_mcq_objective(facts, refs, [], prior, 1)[0][0] is facts[2]
    assert select_mcq_objective(facts, refs, [], prior, 1000)[0][0] is facts[1]


def test_plan_fails_before_generation_when_evidence_or_factual_objectives_are_missing():
    for units, refs, chunks in [([unit("q", "Hãy điền số.")], [Obj(evidence_id="ev1")], []),
                                ([unit("x", "Một sự thật có nguồn.")], [], []),
                                ([unit("x", "Một tiêu đề khác.")], [Obj(evidence_id="ev1")], [Obj(heading="Một tiêu đề khác")]),
                                ([unit("x", "Một sự thật.", status="invalid")], [Obj(evidence_id="ev1")], [])]:
        with pytest.raises(AICoreError) as caught:
            select_mcq_objective(units, refs, chunks, [], 0)
        assert caught.value.error.code == "mcq_no_answerable_objective"
        assert caught.value.error.retryable is False


def test_generation_and_public_metadata_declare_the_single_objective(sample, monkeypatch):
    from app.services import learning
    from app.db.models import LearningArtifact
    client, engine, settings, alice, _, doc, _ = sample
    from app.main import app
    from app.core.config import get_settings
    from edumind_ai_core.providers.fixture import FixtureLLMProvider
    from edumind_ai_core.providers.base import LLMResponse, ProviderMetadata
    import json
    class OfflineProvider(FixtureLLMProvider):
        def generate(self, request):
            if request.task != "content_generate:mcq":
                return super().generate(request)
            unit = request.user_data["knowledge_units"][0]
            concept_ids, ids = [unit["concept_id"]], unit["evidence_ids"]
            payload = {"artifact_id": "offline-mcq", "artifact_type": "mcq", "concept_ids": concept_ids,
                "knowledge_unit_ids": [unit["knowledge_unit_id"]], "evidence_ids": ids,
                "payload": {"kind": "mcq", "question_id": "offline-question", "question_text": "Chọn phát biểu có nguồn.",
                    "options": [{"option_id": "a", "text": unit["content"]}, {"option_id": "b", "text": "Lựa chọn không có nguồn B"}, {"option_id": "c", "text": "Lựa chọn không có nguồn C"}],
                    "correct_option_id": "a", "explanation": unit["content"], "concept_ids": concept_ids,
                    "difficulty": unit["difficulty"], "evidence_ids": ids}}
            return LLMResponse(text=json.dumps(payload), metadata=ProviderMetadata(model="offline", mode="fixture_test", prompt_version=request.prompt_version, latency_ms=1))
    app.dependency_overrides[get_settings] = lambda: settings.model_copy(update={"llm_mode": "real_model"})
    monkeypatch.setattr(learning, "get_llm_provider", lambda _: OfflineProvider())
    index(client, doc, alice)
    original = learning.GENERATOR_BY_TYPE["mcq"]
    captured = []
    class CaptureGenerator:
        def __init__(self, llm): self.generator = original(llm)
        def generate(self, units, context, **kwargs):
            captured.append(units)
            return self.generator.generate(units, context, **kwargs)
    monkeypatch.setitem(learning.GENERATOR_BY_TYPE, "mcq", CaptureGenerator)
    response = client.post(f"/api/v1/learning/documents/{doc}/generate", headers=alice, json={**body("mcq"), "allow_external_processing": True})
    assert response.status_code == 200, response.text
    scope = response.json()["generation_scope"]
    assert len(captured[0]) == 1
    assert scope["knowledge_unit_id"] == captured[0][0].knowledge_unit_id
    assert response.json()["payload"] is None  # No private answers before submission.
    with Session(engine) as db:
        row = db.get(LearningArtifact, response.json()["id"])
        assert row.quality_json["generation_scope"] == scope
        assert row.candidate_json["knowledge_unit_ids"] == [scope["knowledge_unit_id"]]


def test_cache_identity_separates_objectives_on_the_same_source_chunk(sample):
    from app.db.models import Document, SourceChunk
    from app.schemas.learning import GenerateLearningRequest
    from app.services.artifact_cache import context_cache_key
    from app.services.retrieval_pg import chunk_from_db
    _, engine, settings, _, _, doc, _ = sample
    request = GenerateLearningRequest(**body("mcq"))
    with Session(engine) as db:
        document = db.get(Document, doc)
        chunks = tuple(chunk_from_db(chunk) for chunk in db.scalars(select(SourceChunk).where(SourceChunk.document_id == doc)).all())
        first = context_cache_key(document, request, chunks, settings, objective_id="unit-a")
        second = context_cache_key(document, request, chunks, settings, objective_id="unit-b")
        assert first[0] == second[0] and first[1] != second[1]


def test_new_reviewer_model_rechecks_pending_candidate_but_same_review_identity_does_not(sample, monkeypatch):
    from app.main import app
    from app.core.config import get_settings
    from app.services import learning
    from app.services.quality_review import REVIEW_PROMPT_VERSION
    from app.db.models import LearningArtifact
    from edumind_ai_core.providers.fixture import FixtureLLMProvider
    client, engine, settings, alice, _, doc, _ = sample
    index(client, doc, alice)
    initial = client.post(f"/api/v1/learning/documents/{doc}/generate", headers=alice, json=body())
    assert initial.status_code == 200
    with Session(engine) as db:
        row = db.get(LearningArtifact, initial.json()["id"])
        row.validation_status = "needs_review"
        row.quality_json = {**row.quality_json, "validation_status": "needs_review", "semantic_review_method": REVIEW_PROMPT_VERSION, "semantic_review_model": "review-old"}
        db.commit()
    current = settings.model_copy(update={"llm_mode": "real_model", "quality_semantic_review_enabled": True, "review_llm_model": "review-new"})
    app.dependency_overrides[get_settings] = lambda: current
    monkeypatch.setattr(learning, "get_llm_provider", lambda _: FixtureLLMProvider())
    calls = []
    monkeypatch.setattr(learning, "build_quality_review", lambda *args, **kwargs: calls.append(True))
    pending = client.post(f"/api/v1/learning/documents/{doc}/generate", headers=alice, json={**body(), "allow_external_processing": True})
    assert pending.status_code == 200 and pending.json()["status"] == "needs_review"
    assert len(calls) == 1  # An unavailable review cannot approve the candidate.
    current = current.model_copy(update={"review_llm_model": "review-old"})
    again = client.post(f"/api/v1/learning/documents/{doc}/generate", headers=alice, json={**body(), "allow_external_processing": True})
    assert again.status_code == 200 and len(calls) == 1
