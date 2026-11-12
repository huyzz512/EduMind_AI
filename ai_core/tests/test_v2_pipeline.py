"""Offline contracts and behavior tests; no paid inference or private PDFs."""

import json
from datetime import datetime, timezone
from hashlib import sha256

import pytest
from pydantic import SecretStr, ValidationError

from edumind_ai_core.contracts.knowledge import ConceptRelationship, EvidenceReference, KnowledgeUnit
from edumind_ai_core.contracts.errors import fail
from edumind_ai_core.contracts.retrieval import EmbeddingMetadata, RetrievalHit
from edumind_ai_core.contracts.source import SourceChunk
from edumind_ai_core.providers.base import LLMRequest, LLMResponse, ProviderMetadata
from edumind_ai_core.providers.fixture import FixtureLLMProvider
from edumind_ai_core.providers.gemini import HTTPResponse
from edumind_ai_core.v2.contracts import (
    Artifact, ChapterSummary, Claim, FlashcardItem, FlashcardPayload, GenerationInput,
    GenerationScope, MCQItem, MCQOption, MCQPayload, MindmapEdge, MindmapNode,
    MindmapPayload, PreparationIdentity, PreparationInput, PreparationOutput,
    QAPayload, SummaryPayload, V2Evidence, V2KnowledgeUnit,
    error_from_exception,
)
from edumind_ai_core.v2.generation import TaskSpecificGenerator, build_question_blueprint
from edumind_ai_core.v2.preparation import KnowledgePreparer, MemoryPreparationRepository
from edumind_ai_core.v2.provider import (GeminiTokenCounter, ModelProfile, TaskProvider,
                                          check_request_budget, default_profiles)
from edumind_ai_core.v2.quality import (ClaimVerdict, CriticScores, QualityGateV2,
                                        QualityRunner, public_artifact, validate_mindmap)
from edumind_ai_core.v2.retrieval import (HybridRetriever, InMemoryLexicalSearcher,
                                          HybridContext, RankedPassage, reciprocal_rank_fusion)


DOC_HASH = sha256(b"example pdf").hexdigest()
QUOTE = "A pointer stores a memory address."


def chunk(key="c1", text=QUOTE, section="Basics", page=1):
    return SourceChunk(chunk_id=key, document_id="doc1", text=text, heading=section,
                       section=section, page_from=page, page_to=page,
                       source_block_ids=(f"block-{key}",))


def prepared(*, relation=False):
    c = chunk()
    e = EvidenceReference(evidence_id="e1", document_id="doc1", source_chunk_id="c1",
                          quote=QUOTE, page_from=1, page_to=1, chunk_start=0,
                          chunk_end=len(QUOTE), claim_status="supported_claim",
                          support_method="exact_extractive")
    kwargs = {}
    if relation:
        kwargs = {"unit_type": "relation", "relation": ConceptRelationship(
            subject_concept_id="pointer", predicate="stores", object_concept_id="address",
            evidence_ids=("e1",))}
    u = KnowledgeUnit(knowledge_unit_id="k1", concept_id="pointer", concept_name="pointer",
                      content=QUOTE, topic="pointers", difficulty="easy",
                      evidence_ids=("e1",), source_chunk_ids=("c1",), document_id="doc1",
                      extraction_model="mock", prompt_version="knowledge-extraction-v4",
                      validation_status="valid", mode="fixture_test", pipeline_version="2.0.0",
                      **({"unit_type": "fact"} if not relation else kwargs))
    identity = PreparationIdentity(document_id="doc1", document_hash=DOC_HASH,
                                   chunking_version="structure-v1", embedding_revision="rev1",
                                   extraction_model="mock",
                                   extraction_prompt_version="knowledge-extraction-v4")
    output = PreparationOutput(identity=identity,
                               units=(V2KnowledgeUnit(unit=u, content_sha256=sha256(QUOTE.encode()).hexdigest()),),
                               evidence=(V2Evidence(reference=e, quote_sha256=sha256(QUOTE.encode()).hexdigest()),),
                               provider_runs=(), status="ready")
    return c, output


def claim(text=QUOTE, eid="e1"):
    return Claim(claim_id="claim1", text=text, evidence_ids=(eid,))


def summary_artifact(text=QUOTE, source_hash=DOC_HASH):
    payload = SummaryPayload(title="Pointers", outline=("Basics",),
                             chapters=(ChapterSummary(chapter="Basics", text=text,
                                                      claim_ids=("claim1",)),),
                             display_content=text)
    return Artifact(artifact_id="art1", document_id="doc1", kind="summary",
                    payload=payload, claims=(claim(text),), model="mock",
                    prompt_version="v2-summary-1", source_document_hash=source_hash)


class TestCounter:
    model = "mock"

    def count(self, text):
        return len(text.encode("utf-8"))


class FixedJudge:
    def __init__(self, status="supported"):
        self.status = status

    def assess(self, claims, evidence):
        return tuple(ClaimVerdict(claim_id=c.claim_id, status=self.status,
                                  reason_code="semantic_test_verdict") for c in claims)


class FixedCritic:
    def __init__(self, correctness=1.0):
        self.correctness = correctness

    def assess(self, artifact, source_claims):
        return CriticScores(correctness=self.correctness, coverage=1, clarity=1,
                            pedagogy=1, relevance=1, diversity=1)


def test_v2_contract_version_hashes_scope_and_qa_abstention():
    c, output = prepared()
    assert len(output.identity.cache_key) == 64
    changed = output.identity.model_copy(update={"embedding_revision": "rev2"})
    assert changed.cache_key != output.identity.cache_key
    with pytest.raises(ValidationError):
        PreparationIdentity.model_validate({**output.identity.model_dump(), "pipeline_version": "0.1.0"})
    with pytest.raises(ValidationError):
        V2Evidence(reference=output.evidence[0].reference, quote_sha256="0" * 64)
    with pytest.raises(ValidationError):
        PreparationInput(identity=output.identity, chunks=(c,), allow_external_processing=True,
                         authorized_document_ids=("other",))
    with pytest.raises(ValidationError):
        GenerationScope(kind="topic")
    with pytest.raises(ValidationError):
        Artifact(artifact_id="bad", document_id="doc1", kind="qa",
                 payload=QAPayload(answer="No evidence", abstained=True), claims=(claim(),),
                 model="mock", prompt_version="v2-qa-1", source_document_hash=DOC_HASH)
    serialized_error = error_from_exception(fail("provider_rate_limited", "Try again later", "provider",
                                                 retryable=True))
    assert serialized_error.model_dump() == {"contract_version": "2.0.0",
                                             "code": "provider_rate_limited", "stage": "provider",
                                             "retryable": True, "safe_detail": "Try again later"}


def test_task_profiles_retry_policy_and_model_token_counter():
    profiles = default_profiles()
    assert profiles["qa"].max_retries == 1
    assert profiles["extraction"].max_retries == 0
    assert profiles["summary"].max_output_tokens == 6144
    with pytest.raises(ValidationError):
        ModelProfile(task="qa", model="mock", thinking_level="low",
                     context_tokens=1000, max_output_tokens=500, max_retries=2)
    calls = []

    def transport(url, headers, body, timeout):
        calls.append((url, headers, json.loads(body)))
        return HTTPResponse(200, b'{"totalTokens": 7}', {})

    counter = GeminiTokenCounter(model="gemini-3.5-flash-lite",
                                 api_key=SecretStr("TEST-KEY"), transport=transport)
    assert counter.count("con trỏ") == 7
    assert counter.count("con trỏ") == 7 and len(calls) == 1
    assert calls[0][0].endswith(":countTokens")
    assert calls[0][1]["x-goog-api-key"] == "TEST-KEY"
    from edumind_ai_core.providers.base import LLMRequest
    token_request = LLMRequest(task="smoke", system_instruction="Answer briefly",
                               user_data={"question": "hi"}, response_schema={"type": "object"},
                               prompt_version="v2-test")
    assert counter.count_request(token_request) == 7
    assert calls[-1][2]["generateContentRequest"]["model"] == "models/gemini-3.5-flash-lite"
    assert calls[-1][2]["generateContentRequest"]["systemInstruction"]["parts"][0]["text"] == "Answer briefly"
    assert calls[0][2]["contents"][0]["parts"][0]["text"] == "con trỏ"


def test_provider_thinking_and_context_budget():
    from edumind_ai_core.providers.base import LLMRequest
    requests = []

    def transport(url, headers, body, timeout):
        requests.append(json.loads(body))
        return HTTPResponse(200, b'{"candidates":[{"finishReason":"STOP","content":{"parts":[{"text":"{}"}]}}]}', {})

    profile = ModelProfile(task="summary", model="mock", thinking_level="medium",
                           context_tokens=128, max_output_tokens=1000)
    request = LLMRequest(task="summary", system_instruction="Answer using sources",
                         user_data={"text": "hello"}, response_schema={"type": "object"},
                         prompt_version="v2-summary-1")
    provider = TaskProvider(api_key=SecretStr("TEST-KEY"), profiles={"summary": profile}, transport=transport)
    provider.generate("summary", request)
    assert requests[0]["generationConfig"]["thinkingConfig"]["thinkingLevel"] == "MEDIUM"
    assert requests[0]["generationConfig"]["maxOutputTokens"] == 1000
    with pytest.raises(Exception, match="context_budget_exceeded"):
        check_request_budget(request.model_copy(update={"user_data": {"text": "A" * 300}}), profile, TestCounter())
    bounded = ModelProfile(task="summary", model="mock", thinking_level="medium",
                           context_tokens=400, context_window_tokens=500, max_output_tokens=450)
    with pytest.raises(Exception, match="context_budget_exceeded"):
        check_request_budget(request, bounded, TestCounter())


def test_rrf_scope_diversity_budget_and_cache_invalidation():
    metadata = EmbeddingMetadata(model_id="test", model_revision="rev1", dimension=3,
                                 normalized=True, mode="fixture_test")
    chunks = (chunk("c1", "pointer address memory", "A", 1),
              chunk("c2", "pointer points to memory", "A", 2),
              chunk("c3", "address memory in C", "B", 3))
    hits = tuple(RetrievalHit(chunk=c, similarity_score=.9-i*.1, retrieval_rank=i+1,
                              embedding_metadata=metadata) for i, c in enumerate(chunks))
    fused = reciprocal_rank_fusion(hits[:2], (hits[1], hits[2]))
    assert fused[0][0].chunk_id == "c2"
    assert len(fused) == 3

    class Dense:
        embedding_revision = "rev1"
        calls = 0

        def search(self, query, *, authorized_document_ids, limit):
            self.calls += 1
            assert authorized_document_ids == ("doc1",) and limit == 20
            return hits

    class Reranker:
        revision = "rr1"

        def score(self, query, ranked):
            return [.9 if h.chunk_id == "c1" else .8 if h.chunk_id == "c2" else .7 for h in ranked]

    dense = Dense()
    reranker = Reranker()
    retriever = HybridRetriever(dense, InMemoryLexicalSearcher(hits), reranker, TestCounter())
    context = retriever.retrieve("pointer memory", authorized_document_ids=["doc1"], token_budget=100,
                                 top_k=3, source_revision=DOC_HASH)
    assert context.status == "ready" and context.token_count <= 100
    assert len(context.passages) == 3
    assert context.passages[1].hit.chunk.section == "B"  # chapter diversity
    retriever.retrieve("pointer memory", authorized_document_ids=["doc1"], token_budget=100, top_k=3,
                       source_revision=DOC_HASH)
    assert dense.calls == 1
    reranker.revision = "rr2"
    retriever.retrieve("pointer memory", authorized_document_ids=["doc1"], token_budget=100, top_k=3,
                       source_revision=DOC_HASH)
    assert dense.calls == 2
    retriever.retrieve("pointer memory", authorized_document_ids=["doc1"], token_budget=100, top_k=3,
                       source_revision="new-source-hash")
    assert dense.calls == 3
    with pytest.raises(ValueError, match="ACL"):
        class Leak:
            embedding_revision = "rev1"

            def search(self, query, *, authorized_document_ids, limit):
                other = chunk("foreign").model_copy(update={"document_id": "other"})
                return (hits[0].model_copy(update={"chunk": other}),)
        HybridRetriever(Leak(), InMemoryLexicalSearcher(()), reranker, TestCounter()).retrieve(
            "pointer", authorized_document_ids=["doc1"], source_revision=DOC_HASH)


def test_full_candidate_pool_keeps_below_cutoff_and_budget_excluded_sources():
    from types import SimpleNamespace
    metadata=EmbeddingMetadata(model_id="test",model_revision="rev1",dimension=3,normalized=True,mode="fixture_test")
    hits=tuple(RetrievalHit(chunk=chunk(f"candidate-{i}",text),similarity_score=.5,
        retrieval_rank=i+1,embedding_metadata=metadata) for i,text in enumerate(("pointer memory","unrelated content")))
    dense=SimpleNamespace(embedding_revision="rev1",search=lambda *a,**kw:hits)
    lexical=SimpleNamespace(lexical_revision="test",search=lambda *a,**kw:())
    reranker=SimpleNamespace(revision="test",score=lambda query,items:[.9 if h.chunk_id=="candidate-0" else .1 for h in items])
    retriever=HybridRetriever(dense,lexical,reranker,TestCounter())
    context=retriever.retrieve("pointer",authorized_document_ids=("doc1",),min_relevance=.95,source_revision=DOC_HASH)
    assert context.passages==() and context.candidate_pool_complete
    assert [p.rerank_score for p in context.candidates]==[.9,.1]
    budget=retriever.retrieve("pointer",authorized_document_ids=("doc1",),min_relevance=0,token_budget=1,source_revision=DOC_HASH)
    assert budget.passages==() and len(budget.candidates)==2


def test_preparation_fixture_once_and_consent():
    class FixtureTaskProvider:
        def __init__(self):
            self.calls = 0

        def generate(self, task, request):
            assert task == "extraction"
            self.calls += 1
            return FixtureLLMProvider().generate(request)

    source = chunk(text="A pointer stores a memory address. A pointer can be dereferenced.")
    identity = PreparationIdentity(document_id="doc1", document_hash=DOC_HASH,
                                   chunking_version="structure-v1", embedding_revision="rev1",
                                   extraction_model=FixtureLLMProvider.model,
                                   extraction_prompt_version="knowledge-extraction-v4")
    request = PreparationInput(identity=identity, chunks=(source,),
                               allow_external_processing=True, authorized_document_ids=("doc1",))
    profile = ModelProfile(task="extraction", model=FixtureLLMProvider.model,
                           thinking_level="minimal", context_tokens=1000000, max_output_tokens=4096)
    class FixtureCounter(TestCounter):
        model = FixtureLLMProvider.model

    provider = FixtureTaskProvider()
    preparer = KnowledgePreparer(provider=provider, counter=FixtureCounter(),
                                 profile=profile, repository=MemoryPreparationRepository())
    first = preparer.prepare(request)
    second = preparer.prepare(request)
    assert first.status == "ready" and first == second and provider.calls == 1
    assert first.units and first.evidence
    assert first.units[0].unit.pipeline_version == "2.0.0"
    with pytest.raises(Exception, match="external_processing_not_authorized"):
        preparer.prepare(request.model_copy(update={"allow_external_processing": False}))


def test_preparation_multibatch_remaps_provider_local_ids():
    sources = tuple(chunk(key=f"c{i}", text=f"Pointer {i} stores a memory address.") for i in range(9))

    class RepeatedIdsProvider:
        calls = 0

        def generate(self, task, request):
            assert task == "extraction"
            self.calls += 1
            source = request.user_data["sources"][0]
            quote = source["text"]
            payload = {"units": [{"knowledge_unit_id": "k1", "concept_name": "Pointer",
                                  "unit_type": "fact", "content": quote, "topic": "pointers",
                                  "difficulty": "unknown", "document_id": "doc1",
                                  "evidence": [{"evidence_id": "e1", "document_id": "doc1",
                                                "source_chunk_id": source["chunk_id"], "quote": quote,
                                                "chunk_start": 0, "chunk_end": len(quote)}]}]}
            return LLMResponse(text=json.dumps(payload), metadata=ProviderMetadata(
                model="mock", mode="fixture_test", prompt_version=request.prompt_version, latency_ms=1))

    identity = PreparationIdentity(document_id="doc1", document_hash=DOC_HASH,
                                   chunking_version="structure-v1", embedding_revision="rev1",
                                   extraction_model="mock", extraction_prompt_version="knowledge-extraction-v4")
    provider = RepeatedIdsProvider()
    preparer = KnowledgePreparer(provider=provider, counter=TestCounter(),
                                 profile=ModelProfile(task="extraction", model="mock",
                                                      thinking_level="low", context_tokens=1000000,
                                                      max_output_tokens=4096),
                                 repository=MemoryPreparationRepository())
    output = preparer.prepare(PreparationInput(identity=identity, chunks=sources,
                                               allow_external_processing=True,
                                               authorized_document_ids=("doc1",)))
    assert provider.calls == 2
    assert {u.unit.knowledge_unit_id for u in output.units} == {"b1-k1", "b2-k1"}
    assert {e.reference.evidence_id for e in output.evidence} == {"b1-e1", "b2-e1"}


def test_quality_gate_semantic_fail_closed_and_public_serving():
    source, output = prepared()
    gate = QualityGateV2(judge=FixedJudge(), critic=FixedCritic())
    exact = summary_artifact()
    accepted = gate.evaluate(exact, output, chunks=(source,), authorized_document_ids=("doc1",))
    assert accepted.status == "accepted" and accepted.dqs == 1
    assert public_artifact(exact, accepted) is not None
    paraphrase = summary_artifact("Pointers hold memory addresses.")
    assert gate.evaluate(paraphrase, output, chunks=(source,), authorized_document_ids=("doc1",)).status == "accepted"
    unsupported = QualityGateV2(judge=FixedJudge("unsupported"), critic=FixedCritic()).evaluate(
        paraphrase, output, chunks=(source,), authorized_document_ids=("doc1",))
    assert unsupported.status == "rejected" and public_artifact(paraphrase, unsupported) is None
    missing_judge = QualityGateV2(judge=None, critic=None).evaluate(
        paraphrase, output, chunks=(source,), authorized_document_ids=("doc1",))
    assert missing_judge.status == "needs_review"
    forged = exact.model_copy(update={"claims": (claim(eid="fake"),)})
    bad = gate.evaluate(forged, output, chunks=(source,), authorized_document_ids=("doc1",))
    assert bad.status == "rejected" and "unknown_evidence_id" in bad.reason_codes
    wrong_doc = gate.evaluate(exact, output, chunks=(source,), authorized_document_ids=("other",))
    assert wrong_doc.status == "rejected"


def test_mindmap_graph_and_mcq_student_view():
    nodes = (MindmapNode(node_id="n1", concept_id="pointer", label="pointer", claim_ids=("claim1",)),
             MindmapNode(node_id="n2", concept_id="address", label="address", claim_ids=("claim1",)))
    edge = MindmapEdge(source="n1", target="n2", label="stores", claim_ids=("claim1",))
    assert validate_mindmap(MindmapPayload(nodes=nodes, edges=(edge,))) == ()
    extra = MindmapNode(node_id="n3", concept_id="value", label="value", claim_ids=("claim1",))
    assert "mindmap_disconnected" in validate_mindmap(MindmapPayload(nodes=(*nodes, extra), edges=(edge,)))
    options = tuple(MCQOption(option_id=f"o{i}", text=f"Option {i}") for i in range(4))
    item = MCQItem(item_id="q1", blueprint_id="b1", question="What does a pointer store?",
                   options=options, correct_option_id="o1",
                   explanation="It stores a memory address.", difficulty="medium",
                   cognitive_level="understand", claim_ids=("claim1",))
    assert "correct_option_id" not in item.student_view()
    artifact = Artifact(artifact_id="quiz1", document_id="doc1", kind="mcq",
                        payload=MCQPayload(items=(item,)), claims=(claim(),), model="mock",
                        prompt_version="v2-mcq-1", source_document_hash=DOC_HASH)
    source, output = prepared()
    validation = QualityGateV2(judge=FixedJudge(), critic=FixedCritic()).evaluate(
        artifact, output, chunks=(source,), authorized_document_ids=("doc1",))
    served = public_artifact(artifact, validation)
    assert served is not None and "correct_option_id" not in json.dumps(served)
    assert "explanation" not in json.dumps(served)


def test_revision_is_bounded_to_one_pass():
    source, output = prepared()
    initial = summary_artifact("Pointers hold memory addresses.")
    class ChangingJudge:
        calls = 0
        def assess(self, claims, evidence):
            self.calls += 1
            return tuple(ClaimVerdict(claim_id=c.claim_id, status="unsupported" if self.calls == 1 else "supported",
                                      reason_code="review") for c in claims)
    class Reviser:
        calls = 0
        def revise(self, artifact, reasons):
            self.calls += 1
            return artifact.model_copy(update={"artifact_id": "revised"})
    reviser = Reviser()
    final, decision = QualityRunner(QualityGateV2(judge=ChangingJudge(), critic=FixedCritic()), reviser).run(
        initial, output, chunks=(source,), authorized_document_ids=("doc1",))
    assert reviser.calls == 1 and decision.revision_count == 1 and decision.status == "accepted"


def test_question_blueprint_requires_distinct_units():
    _, output = prepared()
    rows = build_question_blueprint([output.units[0].unit], 1, "medium")
    assert rows[0].knowledge_unit_id == "k1"
    with pytest.raises(ValueError):
        build_question_blueprint([output.units[0].unit], 2, "medium")


def test_all_five_generation_pipelines_with_fixture_provider():
    source, output = prepared(relation=True)
    metadata = EmbeddingMetadata(model_id="test", model_revision="rev1", dimension=3,
                                 normalized=True, mode="fixture_test")
    hit = RetrievalHit(chunk=source, similarity_score=.9, retrieval_rank=1,
                       evidence_ids=("e1",), embedding_metadata=metadata)
    context = HybridContext(query="What does a pointer store?", task="qa", status="ready",
                            passages=(RankedPassage(hit=hit, fusion_score=.03,
                                                     rerank_score=.9, rank=1),),
                            token_count=20, tokenizer_model="mock",
                            embedding_revision="rev1", lexical_revision="lex1",
                            reranker_revision="rr1", source_revision=DOC_HASH)
    cited = claim().model_dump()
    node1 = MindmapNode(node_id="n1", concept_id="pointer", label="pointer", claim_ids=("claim1",))
    node2 = MindmapNode(node_id="n2", concept_id="address", label="address", claim_ids=("claim1",))
    options = [MCQOption(option_id=f"o{i}", text=t).model_dump() for i, t in enumerate(
        ("a memory address", "a file name", "a byte count", "a source line"))]
    responses = {
        "summary": [
            {"text": QUOTE, "claims": [cited]},
            {"title": "Pointers", "outline": ["Basics"], "display_content": QUOTE},
        ],
        "flashcard": [{"items": [FlashcardItem(item_id="f1", objective="Recall pointer storage",
                                                front="What does a pointer store?", back=QUOTE,
                                                difficulty="easy", claim_ids=("claim1",)).model_dump()],
                       "claims": [cited]}],
        "mindmap": [{"payload": MindmapPayload(nodes=(node1, node2),
                                                edges=(MindmapEdge(source="n1", target="n2",
                                                                    label="stores", claim_ids=("claim1",)),)).model_dump(),
                     "claims": [cited]}],
        "mcq": [{"items": [{"item_id": "q1", "blueprint_id": "bp-1-k1",
                            "question": "What does a pointer store?", "options": options,
                            "correct_option_id": "o0", "explanation": QUOTE,
                            "difficulty": "medium", "cognitive_level": "remember",
                            "claim_ids": ["claim1"]}], "claims": [cited]}],
        "qa": [{"answer": QUOTE, "abstained": False, "claims": [cited]}],
    }

    class FixtureTaskProvider:
        def generate(self, task, request):
            value = responses[task].pop(0)
            return LLMResponse(text=json.dumps(value), metadata=ProviderMetadata(
                model="mock", mode="fixture_test", prompt_version=request.prompt_version,
                latency_ms=1))

    profiles = {name: ModelProfile(task=name, model="mock", thinking_level="low",
                                   context_tokens=1000000, max_output_tokens=8192)
                for name in ("summary", "flashcard", "mindmap", "mcq", "qa")}
    generator = TaskSpecificGenerator(provider=FixtureTaskProvider(),
                                      counters={name: TestCounter() for name in profiles},
                                      profiles=profiles,
                                      quality=QualityRunner(QualityGateV2(judge=FixedJudge(), critic=FixedCritic())))
    for kind in ("summary", "flashcard", "mindmap", "mcq", "qa"):
        result = generator.generate(GenerationInput(document_id="doc1", kind=kind,
                                                    scope=GenerationScope(kind="document"),
                                                    query="What does a pointer store?",
                                                    allow_external_processing=True),
                                    output, chunks=(source,), authorized_document_ids=("doc1",),
                                    context=context if kind == "qa" else None)
        assert result.artifact.kind == kind and result.validation.status == "accepted"
        assert result.provider_runs
    assert all(not values for values in responses.values())


def test_qa_rejects_citation_outside_retrieved_context():
    source, output = prepared()
    metadata = EmbeddingMetadata(model_id="test", model_revision="rev1", dimension=3,
                                 normalized=True, mode="fixture_test")
    hit = RetrievalHit(chunk=source, similarity_score=.9, retrieval_rank=1,
                       evidence_ids=("e1",), embedding_metadata=metadata)
    context = HybridContext(query="pointer", task="qa", status="ready",
                            passages=(RankedPassage(hit=hit, fusion_score=.03,
                                                     rerank_score=.9, rank=1),),
                            token_count=20, tokenizer_model="mock",
                            embedding_revision="rev1", lexical_revision="lex1",
                            reranker_revision="rr1", source_revision=DOC_HASH)
    class BadProvider:
        def generate(self, task, request):
            return LLMResponse(text=json.dumps({"answer": "Fake answer", "abstained": False,
                                                 "claims": [{"claim_id": "claim1", "text": "Fake",
                                                             "evidence_ids": ["invented"]}]}),
                               metadata=ProviderMetadata(model="mock", mode="fixture_test",
                                                         prompt_version=request.prompt_version, latency_ms=1))
    profile = ModelProfile(task="qa", model="mock", thinking_level="low",
                           context_tokens=1000000, max_output_tokens=2048)
    generator = TaskSpecificGenerator(provider=BadProvider(), counters={"qa": TestCounter()},
                                      profiles={"qa": profile})
    with pytest.raises(Exception, match="unknown_qa_citation"):
        generator.generate(GenerationInput(document_id="doc1", kind="qa",
                                           scope=GenerationScope(kind="document"),
                                           query="pointer", allow_external_processing=True),
                           output, chunks=(source,), authorized_document_ids=("doc1",), context=context)
    request = GenerationInput(document_id="doc1", kind="qa", scope=GenerationScope(kind="document"),
                              query="pointer", allow_external_processing=True)
    with pytest.raises(ValueError, match="revision"):
        generator.generate(request, output, chunks=(source,), authorized_document_ids=("doc1",),
                           context=context.model_copy(update={"source_revision": "stale-hash"}))
    with pytest.raises(ValueError, match="foreign or stale"):
        generator.generate(request, output, chunks=(source.model_copy(update={"text": "changed"}),),
                           authorized_document_ids=("doc1",), context=context)


def test_mcq_batch_regenerates_only_rejected_rows():
    source, output = prepared()
    class BatchProvider:
        calls = 0
        def generate(self, task, request):
            self.calls += 1
            blueprint = request.user_data["blueprint"][0]
            explanation = QUOTE
            correct = "a memory address"
            question = "What does a pointer store?" if self.calls == 1 else "Which value is stored by a pointer?"
            payload = {"items": [{"item_id": f"q{self.calls}", "blueprint_id": blueprint["blueprint_id"],
                                  "question": question,
                                  "options": [{"option_id": f"o{i}", "text": text} for i, text in enumerate(
                                      (correct, "a file name", "a source line", "a byte count"))],
                                  "correct_option_id": "o0", "explanation": explanation,
                                  "difficulty": "medium", "cognitive_level": "remember",
                                  "claim_ids": ["claim1"]}],
                       "claims": [claim().model_dump()]}
            return LLMResponse(text=json.dumps(payload), metadata=ProviderMetadata(
                model="mock", mode="fixture_test", prompt_version=request.prompt_version,
                latency_ms=1))
    class Critic:
        calls = 0
        last_run = None
        def assess(self, artifact, source_claims):
            self.calls += 1
            self.last_run = ProviderMetadata(model='mock', mode='fixture_test',
                prompt_version='critic-test', latency_ms=1, provider_response_id=f'critic-{self.calls}')
            return FixedCritic(correctness=.5 if self.calls == 1 else 1).assess(artifact, source_claims)
    provider = BatchProvider()
    profile = ModelProfile(task="mcq", model="mock", thinking_level="low",
                           context_tokens=1000000, max_output_tokens=8192)
    generator = TaskSpecificGenerator(provider=provider, counters={"mcq": TestCounter()},
                                      profiles={"mcq": profile},
                                      quality=QualityRunner(QualityGateV2(judge=FixedJudge(), critic=Critic())))
    result = generator.generate_mcq_batch(GenerationInput(document_id="doc1", kind="mcq",
                                                              scope=GenerationScope(kind="document"),
                                                              query="pointer", allow_external_processing=True),
                                          output, chunks=(source,), authorized_document_ids=("doc1",))
    assert provider.calls == 2 and result.attempts == 2
    assert len(result.accepted) == 1 and not result.missing_blueprint_ids
    assert len(result.provider_runs) == 4  # two drafts and both critic decisions
    assert [run.provider_response_id for run in result.provider_runs
            if run.provider_response_id] == ['critic-1', 'critic-2']


def test_quality_trace_does_not_reuse_a_skipped_judge_call():
    source, output = prepared()

    class TracedJudge(FixedJudge):
        last_run = None

        def assess(self, claims, evidence):
            self.last_run = ProviderMetadata(model='mock', mode='fixture_test',
                prompt_version='judge-test', latency_ms=1, provider_response_id='judge-once')
            return super().assess(claims, evidence)

    generator = TaskSpecificGenerator(provider=None, counters={}, profiles={},
        quality=QualityRunner(QualityGateV2(judge=TracedJudge(), critic=FixedCritic())))
    first = generator._validate(summary_artifact('A pointer holds a memory address.'), output,
        (source,), ('doc1',), [])
    assert [run.provider_response_id for run in first.provider_runs] == ['judge-once']
    exact = generator._validate(summary_artifact(), output, (source,), ('doc1',), [])
    assert exact.validation.status == 'accepted'
    assert exact.provider_runs == ()


def test_task_provider_trace_records_each_response_once():
    from unittest.mock import patch
    response = LLMResponse(text='{}', metadata=ProviderMetadata(model='mock', mode='fixture_test',
        prompt_version='test', latency_ms=1))
    provider = TaskProvider(api_key=SecretStr('offline-test-key'),
        profiles=default_profiles(generation_model='mock', extraction_model='mock'))
    request = LLMRequest(
        task='test', system_instruction='Synthetic request', user_data={}, response_schema={}, prompt_version='test')
    with patch('edumind_ai_core.v2.provider.GeminiProvider.generate', return_value=response):
        provider.generate('summary', request)
        provider.generate('critic', request)
    assert provider.runs == [response.metadata, response.metadata]
