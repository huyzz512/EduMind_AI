import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {createRequire} from 'node:module';
import vm from 'node:vm';
const ts=createRequire(import.meta.url)('typescript');
const source=name=>readFileSync(new URL(`../${name}`,import.meta.url),'utf8');
const module={exports:{}};
vm.runInNewContext(ts.transpileModule(source('lib/data-quality.ts'),{compilerOptions:{module:ts.ModuleKind.CommonJS,target:ts.ScriptTarget.ES2022}}).outputText,
  {module,exports:module.exports});
const {DATA_STEPS,pipelineStates,pageQualityDisplay,isQualityReport}=module.exports;

test('five pipeline stages use observed completion and never infer embedding from completed preflight',()=>{
  assert.equal(DATA_STEPS.length,5);
  const states=pipelineStates(null,{job_type:'document_preflight',status:'completed',stage:'verified'});
  assert.equal(states.embed,'pending');assert.equal(states.quality,'pending');
  const measured=pipelineStates({stages:[{id:'read',state:'done'},{id:'chunk',state:'done'}]},
    {status:'running',job_type:'learning_generate',stage:'generation_and_quality'});
  assert.equal(measured.quality,'running');assert.equal(measured.embed,'pending');assert.equal(measured.read,'done');
});

test('page heatmap honors 80 percent boundary and keeps measured glyph integrity separate from OCR confidence',()=>{
  const base={character_count:100,broken_character_count:0,needs_ocr:false,warnings:[],character_integrity:1,extraction_confidence:null};
  assert.equal(pageQualityDisplay({...base,extraction_confidence:.8}).tone,'success');
  assert.equal(pageQualityDisplay({...base,extraction_confidence:.79}).tone,'warning');
  assert.equal(pageQualityDisplay({...base,extraction_confidence:.3}).tone,'danger');
  assert.equal(pageQualityDisplay(base).basis,'Toàn vẹn ký tự');
  assert.equal(pageQualityDisplay({...base,extraction_confidence:.9}).basis,'Độ tin cậy parser');
  assert.equal(pageQualityDisplay({...base,broken_character_count:1}).tone,'danger');
  assert.equal(pageQualityDisplay({...base,warnings:['formula_unverified']}).tone,'warning');
  assert.equal(pageQualityDisplay().score,null);assert.equal(pageQualityDisplay().tone,'unknown');
});

test('quality payload guard rejects absent reports without creating zero-quality or done states',()=>{
  for(const value of [null,[],{},'report'])assert.equal(isQualityReport(value),false);
  assert.equal(isQualityReport({document_id:'doc',stages:[],pages:[],chunk_count:0,quality:{}}),true);
});

test('feedback uses server versions, cancellation, native modal and idempotent request fingerprints',()=>{
  const review=source('components/content-review.tsx');
  assert.ok(review.includes('api.reportContent('));assert.ok(review.includes('expected_revision:info.target_revision'));
  assert.ok(review.includes('client_request_id:attempt.current.key'));assert.ok(review.includes('fingerprint'));
  assert.ok(review.includes('write.current?.abort()'));assert.ok(review.includes('read.current?.abort()'));
  assert.ok(review.includes('<StudyDialog'));assert.ok(review.includes('info.verification==="verified_note"'));
  assert.ok(source('components/document-quiz.tsx').includes('target={{type:"quiz_item",id:q.item_id}}'));
  assert.ok(source('components/document-flashcard-deck.tsx').includes('target={{type:"artifact",id:activeCard.artifact.id}}'));
  assert.ok(source('components/study-dialog.tsx').includes('event.stopPropagation(); if (event.key === "Escape")'));
});

test('particles remain CSS-only and disappear under reduced motion; heatmap links to exact Reader page',()=>{
  const css=source('app/globals.css');
  assert.ok(css.includes('edm-data-flow-x'));assert.ok(css.includes('edm-milestone 300ms'));
  const postcss=createRequire(import.meta.url)('postcss');
  const reduced=[];
  postcss.parse(css).walkAtRules('media',rule=>{
    if (/^\(prefers-reduced-motion:\s*reduce\)$/.test(rule.params)) reduced.push(rule);
  });
  assert.equal(reduced.length,1,'One consolidated reduced-motion policy');
  const particleRule=reduced[0].nodes.find(rule=>rule.type==='rule' && rule.selector.includes('.edm-data-connector i'));
  assert.ok(particleRule?.nodes.some(declaration=>declaration.prop==='display' && declaration.value==='none' && declaration.important));
  assert.doesNotMatch(source('components/pipeline-stepper.tsx'),/Math.random|setInterval/);
  assert.ok(source('components/page-quality-heatmap.tsx').includes('?page=${selected}'));
});
