import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {createRequire} from 'node:module';
import vm from 'node:vm';
const require=createRequire(import.meta.url);
const source=readFileSync(new URL('../lib/graph-layout.ts',import.meta.url),'utf8');
const js=require('typescript').transpileModule(source,{compilerOptions:{module:1,target:9}}).outputText;
const context={exports:{},require};vm.runInNewContext(js,context);
const {layoutGraph}=context.exports;
test('graph lays out branches, cycles and disconnected nodes without overlap or identity changes',()=>{
 const nodes=Array.from({length:35},(_,i)=>({id:String(i),width:240,height:100}));
 const edges=nodes.slice(1,25).map(n=>({source:'0',target:n.id}));
 edges.push({source:'1',target:'2'},{source:'2',target:'1'},{source:'missing',target:'3'});
 const before=JSON.stringify({nodes,edges});
 for(const direction of ['LR','TB']){
  const positions=layoutGraph(nodes,edges,direction);
  assert.equal(Object.keys(positions).length,nodes.length);
  for(const a of nodes)for(const b of nodes){if(a.id===b.id)continue;
   const p=positions[a.id],q=positions[b.id];assert.ok(Number.isFinite(p.x)&&Number.isFinite(p.y));
   assert.ok(Math.abs(p.x-q.x)>=240 || Math.abs(p.y-q.y)>=100,'Nodes must not overlap');
  }
 }
 assert.equal(JSON.stringify({nodes,edges}),before);
 assert.deepEqual(Object.keys(layoutGraph([],[])),[]);
});
test('overview opens without generation and distinguishes document structure from knowledge',()=>{
 const view=readFileSync(new URL('../components/document-mindmap-overview.tsx',import.meta.url),'utf8');
 assert.match(view,/api\.documentMindmapOverview/);
 assert.match(view,/controller\.abort/);
 assert.match(view,/data\.knowledge_map/);
 assert.match(view,/insufficient_data/);
 assert.match(view,/Danh sách đề mục dễ đọc/);
});
