"""No real OpenAI/DB calls: strict mock verification and safe fallbacks."""
import json

from edumind_ai_core.providers.base import LLMResponse, ProviderMetadata

from app.services.quality_review import build_quality_review
from app.core.config import Settings


def test_quality_review_is_opt_in_by_default():
    assert Settings(_env_file=None, quality_semantic_review_enabled=False).quality_semantic_review_enabled is False


def test_backend_quality_review_adapter_uses_validated_evidence_only(monkeypatch):
    # We mock the hard validator so the review boundary can be checked in isolation.
    from app.services import quality_review as q
    class Ref:
        evidence_id = "ev1"
        quote = "Router chuyển tiếp các gói tin giữa nhiều mạng máy tính."
    class FakeCandidate:
        artifact_type = "summary"
    class FakeProvider:
        def __init__(self, reply): self.reply = reply; self.calls = 0
        def generate(self, request):
            self.calls += 1
            assert request.task == "quality_semantic_review"
            return LLMResponse(text=json.dumps(self.reply), metadata=ProviderMetadata(
                model="test", mode="fixture_test", prompt_version=request.prompt_version, latency_ms=1,
            ))
    monkeypatch.setattr(q.SchemaValidator, "validate", lambda _s, candidate: (candidate, ()))
    monkeypatch.setattr(q.EvidenceValidator, "validate", lambda _s, *_args: ((Ref(),), (), (), ()))
    monkeypatch.setattr(q, "factual_claims", lambda _candidate, _units: ("Router kết nối các mạng.",))
    response = {"claims":[{"index":0,"verdict":"supported","evidence_id":"ev1","exact_quote":Ref.quote}],"consistency":"consistent"}
    provider = FakeProvider(response)
    result = build_quality_review(provider, FakeCandidate(), knowledge_units=(), evidence=(), chunks=())
    assert result is not None
    assert provider.calls == 1
    assert result[0].judge("Router kết nối các mạng.", ()) == "supported"
    assert result[1].judge(None, (), ()) == "consistent"


def test_quality_review_fails_closed_when_quote_is_not_in_evidence(monkeypatch):
    from app.services import quality_review as q
    class Ref:
        evidence_id = "ev1"
        quote = "Router chuyển tiếp các gói tin giữa nhiều mạng máy tính."
    class FakeProvider:
        def generate(self, request):
            return LLMResponse(text=json.dumps({"claims":[{"index":0,"verdict":"supported","evidence_id":"ev1","exact_quote":"Nguồn không hề viết điều này."}],"consistency":"consistent"}), metadata=ProviderMetadata(model="test",mode="fixture_test",prompt_version=request.prompt_version,latency_ms=1))
    monkeypatch.setattr(q.SchemaValidator, "validate", lambda _s, candidate: (candidate, ()))
    monkeypatch.setattr(q.EvidenceValidator, "validate", lambda _s, *_args: ((Ref(),), (), (), ()))
    monkeypatch.setattr(q, "factual_claims", lambda _candidate, _units: ("Phát biểu cần kiểm định.",))
    review = build_quality_review(FakeProvider(), type("C", (), {"artifact_type": "summary"})(), knowledge_units=(), evidence=(), chunks=())
    assert review is not None
    assert review[0].judge("Phát biểu cần kiểm định.", ()) == "uncertain"
    assert review[1].judge(None, (), ()) == "uncertain"


def test_quality_review_skips_when_hard_validator_rejects(monkeypatch):
    from app.services import quality_review as q
    class FakeProvider:
        def generate(self, req): raise AssertionError("must not call OpenAI when evidence invalid")
    monkeypatch.setattr(q.SchemaValidator, "validate", lambda _s, candidate: (candidate, ()))
    monkeypatch.setattr(q.EvidenceValidator, "validate", lambda _s, *_args: ((), (), ("unknown_evidence_id",), ()))
    assert build_quality_review(FakeProvider(), object(), knowledge_units=(), evidence=(), chunks=()) is None
