"""Current-runtime regressions and an UNAPPLIED Summary proposal; always offline."""

import json
from hashlib import sha256
from pathlib import Path
import re
import socket
from types import ModuleType

import pytest
from pydantic import ValidationError

from edumind_ai_core.contracts.errors import AICoreError
from edumind_ai_core.contracts.knowledge import ExtractionPayload
from edumind_ai_core.contracts.source import SourceChunk, SourceSpan
from edumind_ai_core.evidence.linking import EvidenceReferenceValidator
from edumind_ai_core.knowledge.extraction import ExtractionPromptBuilder, KnowledgeExtractionService
from edumind_ai_core.knowledge.normalization import ConceptNormalizer
from edumind_ai_core.providers.base import LLMResponse, ProviderMetadata
from edumind_ai_core.providers.openai import HTTPResponse, OpenAIProvider, OpenAIProviderConfig
from edumind_ai_core.v2 import generation
from edumind_ai_core.v2.contracts import (
    Artifact, Claim, GenerationInput, GenerationOutput, GenerationScope,
    PreparationIdentity, PreparationInput, PreparationOutput,
)
from edumind_ai_core.v2.preparation import KnowledgePreparer, MemoryPreparationRepository
from edumind_ai_core.v2.provider import ModelProfile, OpenAITokenCounter
from edumind_ai_core.v2.quality import ClaimVerdict, CriticScores, QualityGateV2, QualityRunner

ROOT = Path(__file__).resolve().parents[2]
DATA = json.loads((Path(__file__).parent / 'fixtures/handover_08/p0_cases.json').read_text(encoding='utf-8'))
DOC = DATA['document_id']
MODEL = 'h08-offline-replay'


@pytest.fixture(autouse=True)
def deny_network(monkeypatch):
    def denied(*args, **kwargs):
        raise AssertionError('Handover 08 tests cannot access a network or paid API')
    monkeypatch.setattr(socket.socket, 'connect', denied)
    monkeypatch.setattr(socket.socket, 'connect_ex', denied)
    monkeypatch.setattr(socket, 'create_connection', denied)


class Replay:
    def __init__(self, payloads, model=MODEL):
        self.payloads = list(payloads)
        self.model = model
        self.requests = []

    def generate(self, *args):
        request = args[-1]
        self.requests.append(request)
        assert self.payloads, 'Unexpected provider call in offline replay'
        return LLMResponse(text=json.dumps(self.payloads.pop(0), ensure_ascii=False),
                           metadata=ProviderMetadata(model=self.model, mode='fixture_test',
                               prompt_version=request.prompt_version, latency_ms=0))


def source(text, index, chapter):
    return SourceChunk(chunk_id=f'chunk-{index}', document_id=DOC, text=text,
        section=chapter, heading=chapter, page_from=index, page_to=index, chunk_index=index-1,
        source_block_ids=(f'block-{index}',), dataset_version='h08-synthetic-v1',
        source_spans=(SourceSpan(block_id=f'block-{index}', page_number=index,
            raw_start=0, raw_end=len(text), chunk_start=0, chunk_end=len(text)),))


def sources():
    return tuple(source(row['text'], i, row['chapter']) for i, row in enumerate(DATA['pages'], 1))


def draft(chunk, *, key, concept, quote=None, kind='fact', relation=None):
    quote = quote or chunk.text
    start = chunk.text.index(quote)
    return dict(knowledge_unit_id=key, concept_name=concept, unit_type=kind,
        content=quote, topic='CSDL', difficulty='unknown', document_id=DOC,
        evidence=[dict(evidence_id=f'e-{key}', document_id=DOC, source_chunk_id=chunk.chunk_id,
            quote=quote, chunk_start=start, chunk_end=start+len(quote))], relation=relation, steps=[])


def relation_drafts(chunks):
    normalizer = ConceptNormalizer()
    ids = {name: normalizer.normalize(name).concept.concept_id for name in ('Khóa chính', 'Khóa ngoại')}
    rows = []
    for row in DATA['units']:
        relation = None
        if row['type'] == 'relation':
            relation = dict(subject_concept_id=ids[row['subject']], predicate=row['predicate'],
                object_concept_id=ids[row['object']], evidence_ids=[f"e-{row['id']}"])
        rows.append(draft(chunks[row['page']-1], key=row['id'], concept=row['concept'],
                          quote=row['quote'], kind=row['type'], relation=relation))
    return rows


def prepare(chunks, drafts, *, requested=MODEL, resolved=None, repository=None):
    identity = PreparationIdentity(document_id=DOC,
        document_hash=sha256('\f'.join(c.text for c in chunks).encode()).hexdigest(),
        chunking_version='h08-synthetic-raw-v1', embedding_revision='none',
        extraction_model=requested, extraction_prompt_version=ExtractionPromptBuilder.version)
    replay = Replay([{'units': drafts}], model=resolved or requested)
    service = KnowledgePreparer(provider=replay, counter=OpenAITokenCounter(model=requested),
        profile=profile('extraction', requested), repository=repository or MemoryPreparationRepository())
    request = PreparationInput(identity=identity, chunks=chunks, allow_external_processing=True,
                               authorized_document_ids=(DOC,))
    return service.prepare(request), replay, request


def profile(task, model=MODEL):
    return ModelProfile(task=task, model=model, reasoning_effort='none',
                        context_tokens=100000, max_output_tokens=8192)


class FixtureJudge:
    def assess(self, claims, evidence):
        return tuple(ClaimVerdict(claim_id=c.claim_id, status='supported',
                                 reason_code='injected_fixture_only') for c in claims)


class FixtureCritic:
    def assess(self, artifact, source_claims):
        return CriticScores(correctness=1, coverage=1, clarity=1, pedagogy=1, relevance=1, diversity=1)


def generator(replay, kind, cls=generation.TaskSpecificGenerator, with_critic=False):
    quality = QualityRunner(QualityGateV2(judge=FixtureJudge(), critic=FixtureCritic())) if with_critic else None
    return cls(provider=replay, counters={kind: OpenAITokenCounter(model=MODEL)},
               profiles={kind: profile(kind)}, quality=quality)


def generate(service, prepared, chunks, kind):
    return service.generate(GenerationInput(document_id=DOC, kind=kind,
        scope=GenerationScope(kind='document'), query='CSDL', allow_external_processing=True),
        prepared, chunks=chunks, authorized_document_ids=(DOC,))


def summary_setup(local_ids):
    chunks = tuple(source(DATA['pages'][i % 2]['text'], i+1, f'Chương {i+1}: c1')
                   for i in range(len(local_ids)))
    drafts = [draft(c, key=f'k{i}', concept='Khóa chính') for i, c in enumerate(chunks)]
    prepared, _, _ = prepare(chunks, drafts)
    payloads = [dict(text=c.text, claims=[dict(claim_id=cid, text=c.text,
        evidence_ids=[f'e-k{i}']) for cid in ids]) for i, (c, ids) in enumerate(zip(chunks, local_ids))]
    payloads.append(dict(title='CSDL', outline=[c.section for c in chunks],
                         display_content=' '.join(c.text for c in chunks)))
    return chunks, prepared, Replay(payloads)


@pytest.fixture(scope='module')
def proposed_generator():
    """Apply exact unified hunks in memory only; fail on source drift."""
    path = ROOT / 'docs/ai/proposals/handover_08/summary_claim_namespace.patch'
    patch = path.read_text(encoding='utf-8').splitlines(keepends=True)
    original = Path(generation.__file__).read_text(encoding='utf-8').splitlines(keepends=True)
    updated, cursor, i = [], 0, 2
    while i < len(patch):
        match = re.fullmatch(r'@@ -(\d+)(?:,\d+)? \+\d+(?:,\d+)? @@.*\n?', patch[i])
        assert match, 'Expected unified diff hunk'
        start = int(match.group(1))-1
        updated.extend(original[cursor:start])
        cursor, i = start, i+1
        while i < len(patch) and not patch[i].startswith('@@'):
            line = patch[i]
            if line[0] in ' -':
                assert original[cursor] == line[1:], 'Proposal no longer matches audited source'
                cursor += 1
            if line[0] in ' +':
                updated.append(line[1:])
            i += 1
    updated.extend(original[cursor:])
    module = ModuleType('h08_unapplied_summary_proposal')
    exec(compile(''.join(updated), str(path), 'exec'), module.__dict__)
    return module.TaskSpecificGenerator


@pytest.mark.parametrize('case', DATA['summary_cases'], ids=lambda c: c['id'])
def test_current_summary_collision_replay(case):
    chunks, prepared, replay = summary_setup(case['local_ids'])
    service = generator(replay, 'summary')
    if case['current_error']:
        with pytest.raises(AICoreError) as caught:
            generate(service, prepared, chunks, 'summary')
        assert caught.value.error.code == case['current_error']
        assert len(replay.requests) == len(chunks)  # reduce was never reached
    else:
        assert generate(service, prepared, chunks, 'summary').validation.status == 'needs_review'


@pytest.mark.parametrize('case', DATA['summary_cases'], ids=lambda c: c['id'])
def test_summary_proposal_refs_reduce_provenance_and_roundtrip(proposed_generator, case):
    chunks, prepared, replay = summary_setup(case['local_ids'])
    before = prepared.model_dump(mode='json')
    result = generate(generator(replay, 'summary', proposed_generator, True), prepared, chunks, 'summary')
    assert result.validation.status == 'accepted'  # injected critic, not semantic measurement
    assert prepared.model_dump(mode='json') == before
    claims = {c.claim_id: c for c in result.artifact.claims}
    assert len(claims) == sum(map(len, case['local_ids']))
    reduce = replay.requests[-1].user_data
    assert reduce['claims'] == [c.model_dump() for c in result.artifact.claims]
    assert reduce['chapters'] == [c.model_dump() for c in result.artifact.payload.chapters]
    for i, chapter in enumerate(result.artifact.payload.chapters):
        for local, canonical in zip(case['local_ids'][i], chapter.claim_ids):
            decoded = json.loads(bytes.fromhex(canonical.removeprefix('sc1:')).decode())
            assert decoded == [prepared.identity.cache_key, chunks[i].section, [chunks[i].chunk_id], local]
            assert claims[canonical].evidence_ids == (f'e-k{i}',)
            assert claims[canonical].text == chunks[i].text
    for wrapped in prepared.evidence:
        ref = wrapped.reference
        original = EvidenceReferenceValidator().validate(ref, chunks)
        for span in ref.source_spans:
            assert span.mapping_status == 'exact'
            assert original.text[span.raw_start:span.raw_end] == original.text[span.chunk_start:span.chunk_end]
    assert GenerationOutput.model_validate_json(result.model_dump_json()) == result
    assert Artifact.model_validate_json(result.artifact.model_dump_json()) == result.artifact


def test_summary_proposal_repeat_and_group_order_stability(proposed_generator):
    chunks, prepared, replay = summary_setup([['c1'], ['c1']])
    first = generate(generator(replay, 'summary', proposed_generator), prepared, chunks, 'summary')
    _, _, replay2 = summary_setup([['c1'], ['c1']])
    second = generate(generator(replay2, 'summary', proposed_generator), prepared, tuple(reversed(chunks)), 'summary')
    assert {c.claim_id for c in first.artifact.claims} == {c.claim_id for c in second.artifact.claims}


def test_summary_proposal_rejects_intra_chapter_duplicates(proposed_generator):
    chunks, prepared, replay = summary_setup([['c1', 'c1'], ['c1']])
    with pytest.raises(AICoreError) as caught:
        generate(generator(replay, 'summary', proposed_generator), prepared, chunks, 'summary')
    assert caught.value.error.code == 'duplicate_claim_id'
    assert len(replay.requests) == 1


@pytest.mark.parametrize('mutation', ['duplicate_claim', 'dangling_chapter_reference'])
def test_proposed_summary_retains_artifact_identity_validation(proposed_generator, mutation):
    chunks, prepared, replay = summary_setup([['c1'], ['c1']])
    result = generate(generator(replay, 'summary', proposed_generator), prepared, chunks, 'summary')
    data = result.artifact.model_dump(mode='json')
    if mutation == 'duplicate_claim':
        data['claims'].append(data['claims'][0])
    else:
        data['payload']['chapters'][0]['claim_ids'] = ['missing-claim']
    with pytest.raises(ValidationError):
        Artifact.model_validate(data)


@pytest.mark.parametrize('bad', ['', '   ', 1, None])
def test_summary_proposal_still_rejects_invalid_local_claim_ids(proposed_generator, bad):
    with pytest.raises(ValidationError):
        Claim(claim_id=bad, text='Source claim', evidence_ids=('e1',))
    chunks, prepared, replay = summary_setup([[bad], ['c1']])
    with pytest.raises(AICoreError) as caught:
        generate(generator(replay, 'summary', proposed_generator), prepared, chunks, 'summary')
    assert caught.value.error.code == 'invalid_structured_output'


def mindmap_replay(prepared, *, reverse=False, same_label=False):
    unit = next(u.unit for u in prepared.units if u.unit.unit_type == 'relation')
    relation = unit.relation
    a, b = relation.subject_concept_id, relation.object_concept_id
    return Replay([dict(payload=dict(kind='mindmap', nodes=[
        dict(node_id='n-fk', concept_id=a, label='Khóa' if same_label else 'Khóa ngoại', claim_ids=['r1']),
        dict(node_id='n-pk', concept_id=b, label='Khóa' if same_label else 'Khóa chính', claim_ids=['r1'])],
        edges=[dict(source='n-pk' if reverse else 'n-fk', target='n-fk' if reverse else 'n-pk',
                    label=relation.predicate, claim_ids=['r1'])]),
        claims=[dict(claim_id='r1', text=unit.content, evidence_ids=list(unit.evidence_ids))])])


@pytest.mark.parametrize('same_label', [False, True])
def test_explicit_relation_preparation_to_mindmap(same_label):
    chunks = sources()
    prepared, _, _ = prepare(chunks, relation_drafts(chunks))
    assert [u.unit.unit_type for u in prepared.units] == ['definition', 'definition', 'relation']
    relation = prepared.units[-1].unit.relation
    assert relation.subject_concept_id == prepared.units[1].unit.concept_id
    assert relation.object_concept_id == prepared.units[0].unit.concept_id
    ref = next(e.reference for e in prepared.evidence if e.reference.evidence_id == relation.evidence_ids[0])
    assert ref.quote == DATA['units'][-1]['quote'] and ref.page_from == 2
    EvidenceReferenceValidator().validate(ref, chunks)
    span = ref.source_spans[0]
    assert DATA['pages'][1]['text'][span.raw_start:span.raw_end] == ref.quote
    replay = mindmap_replay(prepared, same_label=same_label)
    result = generate(generator(replay, 'mindmap', with_critic=True), prepared, chunks, 'mindmap')
    assert result.validation.status == 'accepted'
    assert len(result.artifact.payload.nodes) == 2
    assert len({n.concept_id for n in result.artifact.payload.nodes}) == 2
    assert PreparationOutput.model_validate_json(prepared.model_dump_json()) == prepared


@pytest.mark.parametrize('no_relation_source', [False, True])
def test_fact_only_or_genuinely_relation_free_source_fails_clearly(no_relation_source):
    chunks = sources()
    drafts = relation_drafts(chunks)
    if no_relation_source:
        chunks = (chunks[0], source(DATA['units'][1]['quote'], 2, 'Khóa ngoại'))
        drafts = drafts[:2]
    else:
        drafts[-1].update(unit_type='fact', relation=None)
    prepared, _, _ = prepare(chunks, drafts)
    replay = Replay([])
    with pytest.raises(AICoreError) as caught:
        generate(generator(replay, 'mindmap'), prepared, chunks, 'mindmap')
    assert caught.value.error.code == 'no_explicit_relations'
    assert not replay.requests


def test_reversed_generated_edge_is_rejected_against_valid_preparation():
    chunks = sources()
    prepared, _, _ = prepare(chunks, relation_drafts(chunks))
    with pytest.raises(AICoreError) as caught:
        generate(generator(mindmap_replay(prepared, reverse=True), 'mindmap'), prepared, chunks, 'mindmap')
    assert caught.value.error.code == 'invented_mindmap_relation'


@pytest.mark.parametrize('mutation', ['missing', 'forged'])
def test_missing_or_forged_unit_evidence_is_not_accepted(mutation):
    chunks = sources()
    drafts = relation_drafts(chunks)
    if mutation == 'missing':
        drafts[-1]['evidence'] = []
        with pytest.raises(AICoreError) as caught:
            prepare(chunks, drafts)
        assert caught.value.error.code == 'invalid_structured_output'
    else:
        drafts[-1]['evidence'][0]['quote'] = 'This claim does not occur in the source.'
        extracted = KnowledgeExtractionService(Replay([{'units': drafts}])).extract(chunks, permission_status='permitted')
        assert 'invalid_evidence_quote' in {issue.code for issue in extracted.issues}
        prepared, _, _ = prepare(chunks, drafts)
        assert all(u.unit.unit_type != 'relation' for u in prepared.units)


@pytest.mark.xfail(strict=True, reason='P0-R: endpoint membership, relation evidence and direction are not validated upstream')
@pytest.mark.parametrize('mutation', ['unknown_endpoint', 'empty_relation_evidence', 'reversed_extraction'])
def test_relation_acceptance_requirement_not_yet_implemented(mutation):
    chunks = sources()
    drafts = relation_drafts(chunks)
    relation = drafts[-1]['relation']
    if mutation == 'unknown_endpoint':
        relation['object_concept_id'] = 'invented-unregistered-id'
    elif mutation == 'empty_relation_evidence':
        relation['evidence_ids'] = []
    else:
        relation['subject_concept_id'], relation['object_concept_id'] = relation['object_concept_id'], relation['subject_concept_id']
    result = KnowledgeExtractionService(Replay([{'units': drafts}])).extract(chunks, permission_status='permitted')
    prepared, _, _ = prepare(chunks, drafts)
    assert prepared.units[-1].unit.unit_type == 'relation'  # characterization before desired assertion
    assert result.units[-1].validation_status != 'valid'


@pytest.mark.parametrize('case', DATA['model_cases'], ids=lambda c: c['id'])
def test_current_requested_resolved_model_lineage(case):
    chunks = sources()
    if case['current'] == 'ready':
        prepared, _, _ = prepare(chunks, relation_drafts(chunks), requested=case['requested'], resolved=case['resolved'])
        assert prepared.units[0].unit.extraction_model == case['resolved']
    else:
        repo = MemoryPreparationRepository()
        with pytest.raises(ValidationError, match='Extraction lineage mismatch'):
            prepare(chunks, relation_drafts(chunks), requested=case['requested'], resolved=case['resolved'], repository=repo)
        assert not repo._items  # failed lineage never persisted


@pytest.mark.parametrize('requested,resolved', [
    ('gpt-4o-mini', 'gpt-4o-mini-2024-07-18'),
    ('gpt-6.1-sol', 'gpt-6.1-sol'),
    ('gpt-6-luna', 'gpt-6-luna'),
    ('gpt-6.1-terra', 'gpt-6.1-terra'),
])
def test_provider_preserves_resolved_model_using_mock_transport(requested, resolved):
    seen = []
    def transport(url, headers, body, timeout):
        seen.append(json.loads(body))
        return HTTPResponse(200, json.dumps(dict(id='synthetic-response', model=resolved,
            status='completed', output=[dict(type='message', content=[dict(type='output_text', text='{"units":[]}')])])).encode(), {})
    from pydantic import SecretStr
    provider = OpenAIProvider(OpenAIProviderConfig(api_key=SecretStr('offline-placeholder'), model=requested, max_retries=0), transport=transport)
    result = provider.generate(ExtractionPromptBuilder().build(sources(), topic='CSDL'))
    assert seen[0]['model'] == requested
    assert result.metadata.model == resolved
    assert seen[0]['text']['format']['strict'] is True and seen[0]['store'] is False
    assert 'reasoning' not in seen[0]
    # OpenAI adapter marks its responses real_model even for injected transports;
    # this is a transport unit test, never a measured account/model run.


def test_current_cache_pin_revision_isolation_and_alias_cache_limitation():
    chunks = sources()
    repo = MemoryPreparationRepository()
    a, _, request = prepare(chunks, relation_drafts(chunks), requested='fixture-r1', repository=repo)
    b, _, _ = prepare(chunks, relation_drafts(chunks), requested='fixture-r2', repository=repo)
    assert a.identity.cache_key != b.identity.cache_key and len(repo._items) == 2
    again, replay, _ = prepare(chunks, relation_drafts(chunks), requested='fixture-r1', resolved='fixture-r3', repository=repo)
    assert again == a and not replay.requests
    # Cache is explicitly keyed by requested ID only. It cannot observe a provider
    # alias moving after cache creation; this test does NOT claim resolved isolation.
    assert 'resolved_model' not in PreparationIdentity.model_fields


def test_extraction_schema_expects_ids_but_prompt_has_no_registry():
    request = ExtractionPromptBuilder().build(sources(), topic='CSDL')
    assert set(request.user_data) == {'task', 'topic', 'sources'}
    props = request.response_schema['$defs']['ConceptRelationship']['properties']
    assert 'subject_concept_id' in props and 'object_concept_id' in props
    assert ExtractionPayload.model_json_schema()['additionalProperties'] is False
