"""Offline evaluation boundaries, read-only adapters and design-vector checks."""

from datetime import datetime, timezone
from hashlib import sha256
import importlib
import json
from pathlib import Path
import socket
from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from edumind_ai_core.bkt.engine import simulate_learning_sequence
from edumind_ai_core.contracts.knowledge import Concept
from edumind_ai_core.contracts.learning import BKTObservation
from edumind_ai_core.evaluation.gold import HumanEvaluationRecord
from edumind_ai_core.evaluation.metrics import correctness, ratio
from edumind_ai_core.knowledge.normalization import ConceptNormalizer
from edumind_ai_core.quality import QualityGateService
from edumind_ai_core.v2.contracts import GenerationInput, GenerationScope
from edumind_ai_core.v2.generation import TaskSpecificGenerator
from test_generation_quality import generated_summary
from test_handover_08_p0 import Replay, generate, generator, summary_setup

ROOT = Path(__file__).resolve().parents[2]
DESIGN = json.loads((Path(__file__).parent / 'fixtures/handover_08/identity_design_cases.json').read_text(encoding='utf-8'))


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / 'backend'))
    def denied(*args, **kwargs):
        raise AssertionError('Offline evaluation cannot connect to network')
    monkeypatch.setattr(socket.socket, 'connect', denied)
    monkeypatch.setattr(socket, 'create_connection', denied)


@pytest.mark.parametrize('state', ['evaluated', 'partially_evaluated', 'not_evaluated'])
def test_v1_evaluation_states_without_fake_dqs(state):
    candidate, chunk, unit, evidence = generated_summary()
    if state == 'not_evaluated':
        result = QualityGateService().evaluate({'artifact_id': 'invalid'},
            knowledge_units=(unit,), evidence=(evidence,), chunks=(chunk,))
        assert result.validation_status == 'rejected' and result.dqs is None
        assert result.component_scores.format_validity == 0
        assert result.component_scores.grounding is result.component_scores.consistency is None
    elif state == 'partially_evaluated':
        result = QualityGateService().evaluate(candidate, knowledge_units=(unit,),
                                              evidence=(evidence,), chunks=(chunk,))
        assert result.validation_status == 'needs_review' and result.dqs is None
        assert result.component_scores.coverage is None
        assert result.component_scores.grounding == 1
    else:
        report = QualityGateService().evaluate_set((candidate,), knowledge_units=(unit,),
            evidence=(evidence,), chunks=(chunk,), reference_concept_ids=(unit.concept_id,),
            coverage_scope_id='synthetic-only')
        assert report.results[0].validation_status == 'accepted'
        assert report.results[0].dqs == 1  # exact synthetic statement, not research gold


@pytest.mark.parametrize('verdict', ['uncertain', 'bad_quote', 'supported'])
def test_completed_semantic_adapter_may_leave_dqs_null(verdict):
    adapter = importlib.import_module('app.services.quality_review')
    candidate, chunk, unit, evidence = generated_summary()
    paraphrase = 'Cells form the fundamental units of living things.'
    payload = candidate.payload.model_copy(update={'summary_text': paraphrase, 'key_points': (paraphrase,)})
    candidate = type(candidate).model_validate(candidate.model_copy(update={'payload': payload}).model_dump())
    replay = Replay([{'claims': [{'index': 0, 'verdict': 'uncertain' if verdict == 'uncertain' else 'supported',
        'evidence_id': evidence.evidence_id, 'exact_quote': 'Absent quote' if verdict == 'bad_quote' else evidence.quote}],
        'consistency': 'consistent'}])
    reviewers = adapter.build_quality_review(replay, candidate, knowledge_units=(unit,),
                                            evidence=(evidence,), chunks=(chunk,))
    assert reviewers is not None and len(replay.requests) == 1
    report = QualityGateService(grounding=reviewers[0], consistency=reviewers[1]).evaluate_set(
        (candidate,), knowledge_units=(unit,), evidence=(evidence,), chunks=(chunk,),
        reference_concept_ids=(unit.concept_id,), coverage_scope_id='fixture')
    decision = report.results[0]
    if verdict != 'supported':
        assert decision.validation_status == 'needs_review' and decision.dqs is None
        assert decision.component_scores.grounding is decision.component_scores.consistency is None
        assert {'components_not_evaluated', 'answer_content_grounding_rubric',
                'acceptance_thresholds_not_calibrated'}.issubset(decision.warnings)
    else:
        assert decision.validation_status == 'accepted' and decision.dqs == 1


def test_verified_correction_note_is_not_a_correctness_label():
    adapter = importlib.import_module('app.services.content_review')
    row = SimpleNamespace(status='verified', reviewer_id='fixture-reviewer', reporter_id='fixture-author',
                          reviewed_at=datetime(2026, 12, 13, tzinfo=timezone.utc))
    record = adapter.to_human_evaluation_record(row, artifact_id='fixture-prediction',
        gold_record_id='fixture-gold', prediction_sha256='a'*64, rubric_version='h08-design-v1')
    assert record.annotation_status == 'draft'
    assert record.correctness == record.grounding == 'uncertain'
    assert record.annotator_ref is record.reviewed_at is None
    assert correctness((record,)).value is None


def test_human_contract_timezone_and_revision_boundary():
    args = dict(artifact_id='design-only', gold_record_id='design-only-gold', correctness='uncertain',
                grounding='uncertain', annotation_status='draft', rubric_version='draft-rubric')
    with pytest.raises(ValidationError):
        HumanEvaluationRecord(**args, reviewed_at='2026-12-13T00:00:00')
    with pytest.raises(ValidationError):
        HumanEvaluationRecord(**args, artifact_revision='unapproved-new-field')
    # Existing strict record has fingerprint but no revision field: use an external
    # manifest/crosswalk, never silently add it to this contract.
    assert 'prediction_sha256' in HumanEvaluationRecord.model_fields


def test_homonyms_ambiguous_aliases_and_bkt_histories_stay_separate():
    language = Concept(concept_id='java-language', concept_name='Java', normalized_name='java', aliases=('Java language',))
    island = Concept(concept_id='java-island', concept_name='Java', normalized_name='java', aliases=('Java island',))
    registry = ConceptNormalizer((language, island))
    assert registry.normalize('Java').status == 'needs_review'
    assert registry.normalize('Java language').concept.concept_id == 'java-language'
    assert registry.normalize('Java island').concept.concept_id == 'java-island'
    observations = tuple(BKTObservation(observation_id=f'h08-{i}', learner_id='synthetic-learner',
        question_id=f'q{i}', primary_concept_id=cid, concept_ids=(cid,), is_correct=correct,
        observed_at=f'2026-12-13T00:00:0{i}Z') for i, (cid, correct) in enumerate([
            ('java-language', True), ('java-island', False), ('java-language', True)]))
    results = simulate_learning_sequence(observations)
    assert results[1].prior_mastery == results[0].prior_mastery
    assert results[2].prior_mastery == results[0].mastery_next
    assert all(r.multi_concept_policy == 'primary_only' for r in results)


def test_empty_registry_does_not_disambiguate_same_name():
    a, b = ConceptNormalizer().normalize('Java'), ConceptNormalizer().normalize('Java')
    assert a.concept.concept_id == b.concept.concept_id
    # Known limitation: no sense input, so no evidence-based split can be inferred.


def test_cer_count_contract_does_not_clamp_insertion_errors_to_one():
    result = ratio(3, 1, method='design-cer-edit-distance', unit='edits_per_gold_character')
    assert result.value == 3
    assert ratio(0, 0, method='design-cer', unit='edits_per_gold_character').value is None


@pytest.mark.parametrize('case', DESIGN['cases'], ids=lambda c: c['id'])
def test_model_binding_design_vectors_only(case):
    # Executable specification of an exact allowlist, NOT a production resolver.
    status = 'unverified' if case['resolved'] is None else (
        'verified' if case['resolved'] in case['allowed'] else 'mismatch')
    assert status == case['expected']


@pytest.mark.parametrize('field', DESIGN['cache_material_fields'])
def test_proposed_cache_material_isolates_each_revision(field):
    # Design-vector hashing only. Current PreparationIdentity does not implement V3.
    base = {key: f'fixture-{key}-v1' for key in DESIGN['cache_material_fields']}
    changed = {**base, field: f'fixture-{field}-v2'}
    def fingerprint(data):
        return sha256(json.dumps(data, sort_keys=True, ensure_ascii=False, separators=(',', ':')).encode()).hexdigest()
    assert fingerprint(base) != fingerprint(changed)
    assert fingerprint(base) == fingerprint(dict(reversed(list(base.items()))))


def test_artifact_id_is_not_an_execution_fingerprint_in_current_runtime():
    chunks, prepared, replay = summary_setup([['unique']])
    output = generate(generator(replay, 'summary'), prepared, chunks, 'summary')
    request = GenerationInput(document_id=prepared.identity.document_id, kind='summary',
        scope=GenerationScope(kind='document'), query='test', allow_external_processing=True)
    changed = TaskSpecificGenerator._artifact(request, prepared, output.artifact.payload,
        output.artifact.claims, 'different-model', 'different-prompt')
    assert changed.artifact_id == output.artifact.artifact_id
    assert changed.model != output.artifact.model
