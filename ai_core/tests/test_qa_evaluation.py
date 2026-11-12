"""Synthetic QA annotations exercise the workflow; they are never product gold."""
from datetime import datetime,timezone
import json
import sys

import pytest
from pydantic import ValidationError

from edumind_ai_core.contracts.source import SourceChunk
from edumind_ai_core.v2.contracts import Artifact,QAPayload,ValidationResult
from edumind_ai_core.v2.evaluation import (EvaluationCase,EvaluationManifest,SavedPrediction,
                                         verify_gold_references,evaluate_manifest)
from edumind_ai_core.v2.qa_evaluation import (QAReviewCase,QAReviewBundle,QAAnnotation,RetrievalIdentity,
    RetrievalSnapshot,CandidateScore,fingerprint,review_status,calibrate,evaluate_policy,import_reviews,main)
from edumind_ai_core.v2.qa_review_form import render_qa_review_form


def case(key='dev-answer',*,split='development',document_hash='a'*64,scores=(.8,.2)):
    chunks=tuple(SourceChunk(chunk_id=f'{key}-c{i}',document_id=key,
        text=text,page_from=1,page_to=1,source_block_ids=('test-block',)) for i,text in enumerate((
            'Học có giám sát sử dụng các ví dụ đã gán nhãn.','Paris là thủ đô của Pháp.')))
    artifact=Artifact(artifact_id=key+'-answer',document_id=key,source_document_hash=document_hash,
        kind='qa',payload=QAPayload(answer='Không đủ bằng chứng để trả lời.',abstained=True),
        claims=(),model='synthetic-test',prompt_version='synthetic-test')
    identity=RetrievalIdentity(embedding_revision='test-bge',embedding_index_key='b'*64,
        lexical_revision='test-fts',reranker_revision='test-cross-encoder',
        algorithm_version='rrf60-diversity-v1',score_transform='sigmoid')
    ranked=sorted(zip(chunks,scores),key=lambda row:-row[1])
    snapshot=RetrievalSnapshot(identity=identity,candidates=tuple(CandidateScore(chunk_id=c.chunk_id,
        rank=i,rerank_score=s,fusion_score=.01) for i,(c,s) in enumerate(ranked,1)),
        selected_chunk_ids=(),top_k=4,token_budget=4000,min_relevance=.5)
    return QAReviewCase(case_id=key,document_id=key,document_sha256=document_hash,document_name='Synthetic.pdf',
        question='Học có giám sát sử dụng dữ liệu nào?',language='vi',split=split,source_chunks=chunks,
        artifact=artifact,validation=ValidationResult(artifact_id=artifact.artifact_id,status='accepted',
            scores=None,dqs=None,reason_codes=('insufficient_evidence_abstention',)),
        prediction_sha256=fingerprint(artifact),retrieval=snapshot)


def annotation(c,*,answerable=True,relevant=None):
    return QAAnnotation(case_id=c.case_id,case_sha256=c.case_sha256,reviewer_ref='synthetic-reviewer',
        reviewed_at=datetime(2026,11,3,tzinfo=timezone.utc),source_review_complete=True,
        answerable=answerable,relevant_chunk_ids=tuple(relevant) if relevant is not None else (c.source_chunks[0].chunk_id,) if answerable else (),
        reference_answer='Học có giám sát dùng dữ liệu được gán nhãn.' if answerable else 'Nguồn không đề cập thông tin này.',
        answer_correct=not answerable,scores=dict(correctness=4,grounding=4,coverage=4,clarity=4,pedagogy=4,non_duplication=4),
        factual_claims=0,unsupported_claims=0)


def dataset():
    a=case();b=case('dev-unanswerable',document_hash='c'*64,scores=(.6,.1))
    b=b.model_copy(update={'question':'Tài liệu cho biết giá vàng hôm nay là bao nhiêu?'})
    t=case('test-answer',split='test',document_hash='d'*64,scores=(.9,.3))
    u=case('test-unanswerable',split='test',document_hash='e'*64,scores=(.55,.1))
    bundle=QAReviewBundle(experiment_id='synthetic-only',cases=(a,b,t,u))
    return bundle,[annotation(a),annotation(b,answerable=False),annotation(t),annotation(u,answerable=False)]


def test_draft_status_never_creates_gold_or_cutoff():
    bundle,_=dataset()
    assert review_status(bundle)['gold_answer_accuracy'] is None
    with pytest.raises(ValueError,match='complete human labels'):calibrate(bundle,[])
    with pytest.raises(ValidationError): QAAnnotation.model_validate({'case_id':'missing-human-input'})


def test_calibration_uses_only_development_and_records_frozen_identity():
    bundle,labels=dataset();policy,report=calibrate(bundle,labels)
    assert policy.cutoff==.8 and report['best']['candidate_filter_f1']==1
    assert policy.production_approved is False
    changed=list(labels);changed[2]=annotation(bundle.cases[2],relevant=(bundle.cases[2].source_chunks[1].chunk_id,))
    assert calibrate(bundle,changed)[0]==policy
    evaluated=evaluate_policy(bundle,labels,policy)
    assert evaluated['candidate_filter_f1']==1 and evaluated['saved_answer_accuracy']==.5
    assert evaluated['answerable_saved_answer_accuracy']==0 and evaluated['unanswerable_saved_answer_accuracy']==1
    assert evaluated['policy_sha256']==fingerprint(policy)


def test_missing_relevant_source_is_a_false_negative_even_outside_candidate_pool():
    bundle,labels=dataset();c=bundle.cases[0]
    snapshot=c.retrieval.model_copy(update={'candidates':(c.retrieval.candidates[1].model_copy(update={'rank':1}),)})
    changed=c.model_copy(update={'retrieval':snapshot})
    replacement=QAReviewBundle(experiment_id=bundle.experiment_id,cases=(changed,*bundle.cases[1:]))
    labels[0]=annotation(changed,relevant=tuple(source.chunk_id for source in changed.source_chunks))
    _,result=calibrate(replacement,labels)
    assert result['best']['false_negative']==1
    assert result['best']['candidate_pool_recall_ceiling']==.5


def test_calibration_does_not_suggest_cutoff_when_retrieval_misses_all_gold():
    bundle,labels=dataset();changed=bundle.cases[0]
    changed=changed.model_copy(update={'retrieval':changed.retrieval.model_copy(update={'candidates':()})})
    bundle=bundle.model_copy(update={'cases':(changed,*bundle.cases[1:])});labels[0]=annotation(changed)
    with pytest.raises(ValueError,match='inspect retrieval first'):calibrate(bundle,labels)


@pytest.mark.parametrize('fault',['missing','fingerprint','identity','overlap','duplicate','legacy'])
def test_rejects_incomplete_censored_changed_or_leaking_data(fault):
    bundle,labels=dataset();policy,_=calibrate(bundle,labels)
    if fault=='missing':
        with pytest.raises(ValueError):evaluate_policy(bundle,labels[:2],policy)
    elif fault=='fingerprint':
        labels[0]=labels[0].model_copy(update={'case_sha256':'0'*64})
        with pytest.raises(ValueError):calibrate(bundle,labels)
    elif fault=='identity':
        changed=policy.model_copy(update={'identity':policy.identity.model_copy(update={'reranker_revision':'other'})})
        with pytest.raises(ValueError,match='Mixed'):evaluate_policy(bundle,labels,changed)
    elif fault=='overlap':
        changed=policy.model_copy(update={'development_document_hashes':('d'*64,)})
        with pytest.raises(ValueError,match='overlaps'):evaluate_policy(bundle,labels,changed)
    elif fault=='duplicate':
        with pytest.raises(ValueError):calibrate(bundle,labels+[labels[0]])
    else:
        changed=bundle.cases[0].model_copy(update={'retrieval':None})
        bundle=bundle.model_copy(update={'cases':(changed,*bundle.cases[1:])})
        labels[0]=annotation(changed)
        with pytest.raises(ValueError,match='uncensored'):calibrate(bundle,labels)


def test_full_packet_hash_catches_question_or_source_edits_and_bad_labels():
    bundle,labels=dataset();c=bundle.cases[0]
    changed=c.model_copy(update={'question':'Câu hỏi đã thay đổi?'})
    new=bundle.model_copy(update={'cases':(changed,*bundle.cases[1:])})
    with pytest.raises(ValueError,match='fingerprint'):calibrate(new,labels)
    for update in ({'source_review_complete':False},{'source_review_complete':1},{'answerable':'true'},
                   {'reviewed_at':'2026-11-03T00:00:00'},{'relevant_chunk_ids':()}, {'reference_answer':'     '}):
        with pytest.raises(ValidationError): QAAnnotation.model_validate({**labels[0].model_dump(mode='json'),**update})


def test_import_creates_hashed_gold_and_preserves_original_manifest(tmp_path):
    bundle,labels=dataset()
    predictions=tuple(SavedPrediction(case_id=c.case_id,method='synthetic-model',artifact=c.artifact,
        validation=c.validation,prediction_sha256=c.prediction_sha256) for c in bundle.cases)
    cases=tuple(EvaluationCase(case_id=c.case_id,document_id=c.document_id,document_sha256=c.document_sha256,
        artifact_kind='qa',language='vi',source_type='born_digital',split=c.split,gold_annotation_status='draft') for c in bundle.cases)
    manifest=EvaluationManifest(experiment_id=bundle.experiment_id,rubric_version='v2-human-1',cases=cases,
        predictions=predictions,methods=('synthetic-model',))
    updated=import_reviews(bundle,labels,manifest,tmp_path/'reviewed')
    verify_gold_references(updated,tmp_path/'reviewed')
    assert evaluate_manifest(updated)['gold_coverage']['qa']==4
    assert manifest.reviews==() and all(c.gold_annotation_status=='draft' for c in manifest.cases)
    with pytest.raises(FileExistsError):import_reviews(bundle,labels,manifest,tmp_path/'reviewed')


def test_cli_outputs_new_policy_and_test_report_without_overwrite(tmp_path,monkeypatch):
    bundle,labels=dataset();source=tmp_path/'qa.json';reviews=tmp_path/'annotations.json'
    source.write_text(bundle.model_dump_json(),encoding='utf-8')
    reviews.write_text(json.dumps([r.model_dump(mode='json') for r in labels]),encoding='utf-8')
    output=tmp_path/'policy'
    monkeypatch.setattr(sys,'argv',['qa','calibrate',str(source),str(reviews),str(output)])
    main();assert json.loads((output/'policy.json').read_text('utf-8'))['cutoff']==.8
    with pytest.raises(FileExistsError):main()
    monkeypatch.setattr(sys,'argv',['qa','evaluate',str(source),str(reviews),str(output/'policy.json'),str(tmp_path/'test')])
    main();assert json.loads((tmp_path/'test/results.json').read_text('utf-8'))['split']=='test'


def test_html_packet_cannot_break_out_of_json_script():
    bundle,_=dataset();c=bundle.cases[0]
    malicious='</script><script>globalThis.PWNED=1</script>'
    c=c.model_copy(update={'question':malicious,'document_name':malicious})
    html=render_qa_review_form(bundle.model_copy(update={'cases':(c,)}))
    assert malicious not in html and '\\u003c/script\\u003e' in html
    assert 'connect-src \'none\'' in html and 'localStorage' not in html and 'fetch(' not in html
    assert 'textContent=text' in html


def test_offline_form_requires_gold_before_answer_and_downloads_valid_annotation():
    """Exercise browser-side form state with a minimal DOM, without network/browser dependencies."""
    import shutil
    import subprocess
    node=shutil.which('node')
    if not node:pytest.skip('Node is required to exercise offline review JavaScript')
    bundle,_=dataset();bundle=bundle.model_copy(update={'cases':(bundle.cases[0],)})
    html=render_qa_review_form(bundle)
    data=html.split('<script type="application/json" id="bundle">')[1].split('</script>')[0]
    script=html.split('<script>')[1].split('</script>')[0]
    driver=r'''
const vm=require('node:vm'),assert=require('node:assert/strict');
class Element {
 constructor(tag){this.tag=tag;this.children=[];this.value='';this.checked=false;this.disabled=false;this.own='';}
 set textContent(value){this.own=value;this.children=[];}
 get textContent(){return this.own+this.children.map(c=>c.textContent).join('');}
 append(child){this.children.push(child);}
 replaceChildren(){this.children=[];this.own='';}
 querySelectorAll(selectors){const tags=selectors.split(',');return this.children.flatMap(c=>[...(tags.includes(c.tag)?[c]:[]),...c.querySelectorAll(selectors)]);}
 addEventListener(){} scrollIntoView(){} click(){if(this.onclick)this.onclick();}
}
const ids={};for(const id of ['reviewer','case','progress','view','message','download','bundle'])ids[id]=new Element(id==='case'?'select':'div');
ids.bundle.textContent=DATA;
let downloaded;
const context=vm.createContext({document:{getElementById:id=>ids[id],createElement:tag=>new Element(tag),createTextNode:text=>{const n=new Element('#text');n.textContent=text;return n;}},
 window:{addEventListener(){},confirm(){return true;}},Blob,URL:{createObjectURL:blob=>{downloaded=blob;return 'blob:synthetic';},revokeObjectURL(){}},setTimeout(){},console});
vm.runInContext(SCRIPT,context);
const view=ids.view;
assert.equal(view.textContent.includes('Không đủ bằng chứng để trả lời.'),false,'AI answer visible before independent gold');
function button(text){return view.querySelectorAll('button').find(e=>e.textContent===text);}
button('Khóa phần nguồn, xem câu trả lời AI').click();
assert.equal(view.textContent.includes('2. Chấm câu trả lời đã lưu'),false,'Incomplete source review was accepted');
const selects=view.querySelectorAll('select');selects[0].value='yes';selects[1].value='no';selects[2].value='yes';
view.querySelectorAll('textarea')[0].value='Học có giám sát sử dụng dữ liệu đã gán nhãn.';
view.querySelectorAll('input')[0].checked=true;
button('Khóa phần nguồn, xem câu trả lời AI').click();
assert.equal(view.textContent.includes('Không đủ bằng chứng để trả lời.'),true);
const later=view.querySelectorAll('select').slice(3);later[0].value='no';for(const s of later.slice(1))s.value='4';
const inputs=view.querySelectorAll('input').filter(e=>e.type==='number');for(const n of inputs)n.value='0';
ids.reviewer.value='synthetic-ui-reviewer';button('Lưu đánh giá câu này').click();
assert.equal(ids.download.disabled,false);ids.download.click();
downloaded.text().then(text=>{const labels=JSON.parse(text);assert.equal(labels.length,1);assert.equal(labels[0].source_review_complete,true);assert.equal(labels[0].answerable,true);assert.equal(labels[0].answer_correct,false);process.stdout.write(text);});
'''
    program='const DATA='+json.dumps(data)+'; const SCRIPT='+json.dumps(script)+';\n'+driver
    completed=subprocess.run([node],input=program,text=True,capture_output=True,encoding='utf-8',timeout=20)
    assert completed.returncode==0,completed.stderr
    parsed=QAAnnotation.model_validate(json.loads(completed.stdout)[0])
    assert parsed.case_sha256==bundle.cases[0].case_sha256
