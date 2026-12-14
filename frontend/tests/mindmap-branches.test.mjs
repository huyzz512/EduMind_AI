import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {createRequire} from 'node:module';
import vm from 'node:vm';
const require=createRequire(import.meta.url),module={exports:{}};
vm.runInNewContext(require('typescript').transpileModule(readFileSync(new URL('../lib/mindmap-branches.ts',import.meta.url),'utf8'),{compilerOptions:{module:1,target:9}}).outputText,{module,exports:module.exports});
const {outlineBranch,knowledgeBranch}=module.exports;
const root={id:'document',kind:'document',label:'Large PDF',page:null,chunk_id:null};
const nodes=Array.from({length:120},(_,i)=>({id:'s'+i,kind:'section',label:'Chủ đề '+i,page:i+1,chunk_id:'chunk'+i}));

test('large outline starts with at most six branches and preserves every original source member',()=>{
 const source=[root,...nodes],before=JSON.stringify(source),start=outlineBranch(source,null);
 assert.ok(start.nodes.length<=7&&start.edges.length<=6);
 const seen=[];
 for(const group of start.groups){
  const first=outlineBranch(source,group.id);
  for(let page=0;page<first.pages;page++){
   const model=outlineBranch(source,group.id,page);
   assert.ok(model.nodes.length<=13&&model.edges.length<=12);
   const children=model.nodes.filter(n=>n.kind==='section');assert.ok(children.length<=6);seen.push(...children.map(n=>n.id));
   assert.ok(children.every(n=>nodes.some(original=>original===n)));
  }
 }
 assert.deepEqual(seen.sort(),nodes.map(n=>n.id).sort());assert.equal(JSON.stringify(source),before);
});
test('single page groups paginate; small and empty outlines keep their exact nodes',()=>{
 const source=[root,...nodes.slice(0,20).map(n=>({...n,page:2}))];
 const group=outlineBranch(source,null).groups[0];
 assert.equal(outlineBranch(source,group.id,999).page,3);
 assert.equal(outlineBranch(source,group.id,-3).page,0);
 assert.equal(outlineBranch([root,...nodes.slice(0,4)],null).nodes.length,5);
 assert.equal(outlineBranch([],null).edges.length,0);
});
test('knowledge branch limits rays while keeping canonical identities, directions and evidence',()=>{
 const nodes=Array.from({length:61},(_,i)=>({node_id:'id'+i,label:'same label',concept_id:'concept'+i}));
 const edges=nodes.slice(1).map((n,i)=>({source:i%2?'id0':n.node_id,target:i%2?n.node_id:'id0',evidence_ids:['e'+i]}));
 const original=JSON.stringify({nodes,edges});const first=knowledgeBranch(nodes,edges,null);
 assert.equal(first.focusId,'id0');const seen=[];
 for(let page=0;page<first.pages;page++){
  const model=knowledgeBranch(nodes,edges,'id0',page);
  assert.ok(model.nodes.length<=7&&model.edges.length<=6);
  assert.ok(model.edges.every(edge=>edges.includes(edge)));seen.push(...model.edges);
 }
 assert.equal(new Set(seen).size,edges.length);assert.equal(JSON.stringify({nodes,edges}),original);
 assert.equal(knowledgeBranch(nodes,edges,'id60').focusId,'id60');
 assert.equal(knowledgeBranch([],[],null).nodes.length,0);
});
