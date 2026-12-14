import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {createRequire} from 'node:module';
import vm from 'node:vm';
const require=createRequire(import.meta.url),module={exports:{}};
vm.runInNewContext(require('typescript').transpileModule(readFileSync(new URL('../lib/quiz-generation.ts',import.meta.url),'utf8'),{compilerOptions:{module:1,target:9}}).outputText,{module,exports:module.exports});
const {fillQuizPool}=module.exports;
const candidate=status=>({status,rejection_reasons:[],warnings:[]});

test('three non-growing requests stop a paid batch even when an accepted response is a duplicate',async()=>{
 let calls=0,reads=0;
 const result=await fillQuizPool({available:3,target:20,generate:async()=>candidate(['needs_review','accepted','rejected'][calls++]),readAvailable:async()=>{reads++;return 3;},shouldStop:()=>false,onProgress:()=>{}});
 assert.equal(calls,3);assert.equal(reads,3);assert.equal(result.reason,'no_growth');assert.equal(result.available,3);
 assert.equal(result.counts.repeated,1);assert.equal(result.counts.needsReview,1);assert.equal(result.counts.rejected,1);
});
test('real pool growth resets the streak; successful fill finishes at the requested size',async()=>{
 let calls=0;const sizes=[1,1,2,2,2,3];
 const result=await fillQuizPool({available:1,target:3,generate:async()=>{calls++;return candidate('accepted');},readAvailable:async()=>sizes.shift(),shouldStop:()=>false,onProgress:()=>{}});
 assert.equal(calls,6);assert.equal(result.reason,'complete');assert.equal(result.counts.added,2);
});
test('cancellation prevents future calls and errors never retry automatically',async()=>{
 let calls=0,stop=false;
 const options={available:0,target:5,generate:async()=>{calls++;stop=true;return candidate('accepted');},readAvailable:async()=>1,shouldStop:()=>stop,onProgress:()=>{}};
 const result=await fillQuizPool(options);assert.equal(calls,1);assert.equal(result.reason,'cancelled');assert.equal(result.available,1);
 const cancelled=await fillQuizPool(options);assert.equal(cancelled.attempts,0);assert.equal(calls,1);
 const error=new Error('transport');const failed=await fillQuizPool({...options,shouldStop:()=>false,generate:async()=>{throw error;}});
 assert.equal(failed.reason,'error');assert.equal(failed.error,error);assert.equal(failed.attempts,1);
});
test('a complete pool has no paid call and productive batches retain a hard attempt cap',async()=>{
 let calls=0;const result=await fillQuizPool({available:5,target:5,generate:async()=>{calls++;return candidate('accepted');},readAvailable:async()=>5,shouldStop:()=>false,onProgress:()=>{}});
 assert.equal(calls,0);assert.equal(result.reason,'complete');assert.equal(result.limit,0);
 let size=0;const capped=await fillQuizPool({available:0,target:100,generate:async()=>{calls++;return candidate('accepted');},readAvailable:async()=>++size,shouldStop:()=>false,onProgress:()=>{}});
 assert.equal(calls,60);assert.equal(capped.reason,'limit');assert.equal(capped.available,60);
});

test('unanswerable retrieval scopes are skipped, not recorded as rejected learning artifacts',async()=>{
 let calls=0;const sizes=[0,1,1,1,1];
 const result=await fillQuizPool({available:0,target:3,generate:async()=>++calls===1?{status:'no_source'}:candidate('accepted'),readAvailable:async()=>sizes.shift(),shouldStop:()=>false,onProgress:()=>{}});
 assert.equal(calls,5);assert.equal(result.counts.sourcesSkipped,1);assert.equal(result.counts.rejected,0);
 assert.equal(result.counts.added,1);assert.equal(result.reason,'no_growth');
});
