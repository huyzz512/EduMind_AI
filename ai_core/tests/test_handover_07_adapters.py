"""Read-only compatibility tests against Dai's existing platform adapters.

No backend files, database, server, provider, or environment settings are changed.
The confidence/reader tests require the optional platform dependencies.
"""

from copy import deepcopy
from hashlib import sha256
import importlib
import json
from pathlib import Path
import socket
from types import SimpleNamespace

import pytest

from edumind_ai_core.contracts.errors import AICoreError
from edumind_ai_core.contracts.source import SourceChunk
from edumind_ai_core.providers.base import LLMRequest, LLMResponse, ProviderMetadata
from edumind_ai_core.v2.contracts import Claim, PreparationOutput
from edumind_ai_core.v2.quality import ProviderSemanticJudge

ROOT = Path(__file__).resolve().parents[2]
FIXTURES = Path(__file__).parent / "fixtures/handover_07"


def cases(name):
    return json.loads((FIXTURES / f"{name}.json").read_text(encoding="utf-8"))["cases"]


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / "backend"))
    def deny(*args, **kwargs): raise AssertionError("Offline adapter review cannot open a socket")
    monkeypatch.setattr(socket.socket, "connect", deny)


@pytest.fixture
def compact():
    return importlib.import_module("app.services.compact_prompt")


def prepared():
    case = cases("learning_cases")[0]
    return (PreparationOutput.model_validate(case["preparation"]),
            [SourceChunk.model_validate(row) for row in case["chunks"]])


def request(preparation):
    return LLMRequest(task="v2_mcq", system_instruction="Use validated units.",
        user_data={"units": [w.unit.model_dump(mode="json") for w in preparation.units],
                   "evidence": [w.reference.model_dump(mode="json") for w in preparation.evidence]},
        response_schema={"$defs": {"Claim": Claim.model_json_schema()}}, prompt_version="handover-fixture-v1")


class WireProvider:
    def __init__(self, payload):
        self.payload, self.requests, self.runs = payload, [], []
    def generate(self, task, req):
        self.requests.append(req)
        return LLMResponse(text=json.dumps(self.payload), metadata=ProviderMetadata(model="handover-fixture",
            mode="fixture_test", prompt_version=req.prompt_version, latency_ms=0))


@pytest.mark.parametrize("case", cases("compact_cases"), ids=lambda c: c["id"])
def test_transport_alias_errors_and_restore(compact, case):
    output, chunks = prepared()
    base = WireProvider(case["response"])
    provider = compact.CompactTaskProvider(base, output, chunks, 3000)
    original = request(output)
    if "error" in case["expected"]:
        with pytest.raises(AICoreError) as caught: provider.generate("mcq", original)
        assert caught.value.error.code == case["expected"]["error"]
        return
    result = provider.generate("mcq", original)
    restored = Claim.model_validate(json.loads(result.text)["claims"][0])
    assert restored.evidence_ids == (output.evidence[0].reference.evidence_id,)
    assert base.requests[0].user_data["units"][0]["content"] == output.units[0].unit.content
    assert "quote" not in json.dumps(base.requests[0].user_data)
    assert "evidence_ids" in original.response_schema["$defs"]["Claim"]["properties"]


@pytest.mark.parametrize("mutation", ["missing", "duplicate", "foreign", "changed_text"])
def test_source_chunk_missing_duplicate_foreign_and_stale_content(compact, mutation):
    output, chunks = prepared()
    if mutation == "missing": chunks = []
    if mutation == "duplicate": chunks = chunks * 2
    if mutation in {"foreign", "changed_text"}:
        raw = chunks[0].model_dump(mode="json")
        if mutation == "foreign": raw["document_id"] = "foreign"
        else:
            raw["text"] = "Changed source revision."
            raw.pop("content_sha256")
            raw.pop("token_count")
        chunks = [SourceChunk.model_validate(raw)]
    with pytest.raises(AICoreError) as caught:
        compact.CompactTaskProvider(WireProvider({}), output, chunks, 3000)
    expected = {"missing": "unknown_source_chunk", "duplicate": "unknown_source_chunk",
                "foreign": "evidence_document_mismatch", "changed_text": "invalid_evidence_quote"}
    assert caught.value.error.code == expected[mutation]


def test_quote_hash_alone_cannot_validate_wrong_source_text(compact):
    output, chunks = prepared()
    data = output.model_dump(mode="json")
    wrapped = data["evidence"][0]
    wrapped["reference"]["quote"] = "An invented source."
    wrapped["reference"]["chunk_end"] = len(wrapped["reference"]["quote"])
    wrapped["quote_sha256"] = sha256(wrapped["reference"]["quote"].encode()).hexdigest()
    changed = PreparationOutput.model_validate(data)
    with pytest.raises(AICoreError, match="invalid_evidence_quote"):
        compact.CompactTaskProvider(WireProvider({}), changed, chunks, 3000)


def test_entailment_judge_receives_verbatim_evidence_after_compaction(compact):
    output, chunks = prepared()
    base = WireProvider({"verdicts": [{"claim_id": "claim", "status": "uncertain", "reason_code": "fixture"}]})
    adapter = compact.CompactTaskProvider(base, output, chunks, 3000)
    reference = output.evidence[0].reference
    claim = Claim(claim_id="claim", text="A paraphrase requiring independent review.", evidence_ids=(reference.evidence_id,))
    verdict = ProviderSemanticJudge(adapter).assess([claim], {reference.evidence_id: reference.quote})
    assert verdict[0].status == "uncertain"
    assert base.requests[0].user_data["evidence"] == {reference.evidence_id: reference.quote}


def test_context_budget_failure_occurs_before_provider_call(compact):
    output, chunks = prepared()
    base = WireProvider({})
    adapter = compact.CompactTaskProvider(base, output, chunks, 1)
    with pytest.raises(AICoreError, match="context_budget_exceeded"):
        adapter.generate("mcq", request(output))
    assert not base.requests


def test_repeated_wire_claim_id_is_rejected_by_core_after_alias_restore(compact):
    from edumind_ai_core.v2.contracts import Artifact
    from pydantic import ValidationError
    output, chunks = prepared()
    data = deepcopy(cases("learning_cases")[0]["artifact"])
    claim = {"claim_id": "claim-formula", "text": chunks[0].text, "chunk_id": "c1"}
    adapter = compact.CompactTaskProvider(WireProvider({"claims": [claim, claim]}), output, chunks, 3000)
    restored = adapter.generate("mcq", request(output))
    data["claims"] = json.loads(restored.text)["claims"]
    with pytest.raises(ValidationError, match="Duplicate claim IDs"):
        Artifact.model_validate(data)


@pytest.fixture
def product_observations():
    pytest.importorskip("sqlalchemy", reason="Optional platform adapter dependencies are not installed")
    pytest.importorskip("fastapi", reason="Optional platform adapter dependencies are not installed")
    return (importlib.import_module("app.services.document_quality"),
            importlib.import_module("app.services.learning_sources"))


@pytest.mark.parametrize("value", [None, True, float("nan"), -1, 1.01, "0.95"])
def test_missing_or_invalid_confidence_stays_null(product_observations, value):
    quality, _ = product_observations
    page = SimpleNamespace(page_number=1, raw_text="Sạch nhưng chưa được đo OCR.", needs_ocr=False,
                           diagnostics={"extraction_confidence": value})
    observation = quality.page_observation(page)
    assert observation["character_integrity"] == 1
    assert observation["extraction_confidence"] is None


def test_reader_cross_page_unicode_and_unknown_mapping(product_observations):
    _, sources = product_observations
    for case in cases("source_cases"):
        if case["id"] not in {"cross_page_unicode", "unknown_after_normalization"}: continue
        raw = case["chunks"][0]
        chunk = SimpleNamespace(**raw, id=raw["chunk_id"])
        pages = {p["page_number"]: SimpleNamespace(**p) for p in case["parsed_document"]["pages"]}
        evidence = {**case["draft"], "page_from": raw["page_from"], "page_to": raw["page_to"]}
        target = sources.exact_reader_target(chunk, evidence, pages)
        if case["id"] == "unknown_after_normalization":
            assert target is None
        else:
            assert target["page"] == 1 and target["quote"].startswith("🧪")
            assert target["rawEnd"] == len(target["quote"])
            pages[1].raw_text = "stale raw page"
            pages[2].raw_text = "stale raw page"
            assert sources.exact_reader_target(chunk, evidence, pages) is None


def test_stale_learning_snapshot_cannot_serve_even_valid_quote(product_observations):
    _, sources = product_observations
    output, chunks = prepared()
    ref = output.evidence[0].reference
    document = SimpleNamespace(id=ref.document_id, sha256="f" * 64)
    artifact = SimpleNamespace(validation_status="accepted", quality_json={
        "source_revision_sha256": output.identity.document_hash,
        "evidence_ids": [ref.evidence_id], "source_references": [ref.model_dump(mode="json")]})
    result = sources.verified_source_references(document, artifact, {chunks[0].chunk_id: chunks[0]})
    assert result == {"references": [], "status": "source_metadata_unavailable"}


def test_stale_preparation_revision_is_rejected_before_database_read(product_observations):
    pytest.importorskip("pydantic_settings", reason="Optional platform dependencies are not installed")
    generation = importlib.import_module("app.services.v2_generation")
    output, _ = prepared()
    document = SimpleNamespace(id=output.identity.document_id, sha256="f" * 64)
    state = SimpleNamespace(document_id=document.id, document_hash=output.identity.document_hash)
    # A DB object with no methods ensures a stale revision fails before any query.
    with pytest.raises(generation.GenerationFailure, match="document_revision_changed"):
        generation.load_generation_sources(object(), document, state, object())
