import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import vm from 'node:vm';
const require = createRequire(import.meta.url), ts = require('typescript');
const source = name => readFileSync(new URL(`../${name}`,import.meta.url),'utf8');
function load(name, globals = {}, dependencies = {}) {
  const context = { module:{exports:{}}, Error, AbortController, URLSearchParams, setTimeout, clearTimeout,
    require:id=>{assert.ok(id in dependencies,`Unexpected dependency: ${id}`);return dependencies[id];}, ...globals };
  context.exports=context.module.exports;
  vm.runInNewContext(ts.transpileModule(source(`lib/${name}.ts`),{compilerOptions:{module:ts.ModuleKind.CommonJS,target:ts.ScriptTarget.ES2022}}).outputText,context);
  return context.module.exports;
}
const navigation = load('reader-navigation');

test('Huy handover: same-label concepts keep independent nodes, sourced edges and BKT identities',()=>{
  const pack=JSON.parse(readFileSync(new URL('../../ai_core/tests/fixtures/handover_07/concept_cases.json',import.meta.url),'utf8'));
  const entries=pack.cases.find(item=>item.id==='ambiguous_alias').registry;
  const nodes=entries.map((entry,i)=>({node_id:`n${i}`,concept_id:entry.concept_id,label:entry.aliases[0],evidence_ids:[`e${i}`]}));
  const edge={source:'n0',target:'n1',evidence_ids:['e0']};
  const input={kind:'mindmap',nodes,edges:[edge]};
  const before=JSON.stringify(input);
  const helper=load('mindmap-display',{}, {'@/lib/text':load('text')});
  const graph=helper.prepareMindmap(input);
  assert.equal(graph.nodes.length,2);assert.equal(graph.omitted,0);assert.equal(graph.edges.length,1);
  const mastery=helper.mapConceptMastery(graph.nodes,entries.map((entry,i)=>({concept_id:entry.concept_id,mastery:i?.2:.9,mastery_category:i?'weak':'strong'})));
  assert.equal(mastery.get('n0').value,.9);assert.equal(mastery.get('n1').value,.2);
  const labels=helper.conceptLabelsFromArtifacts([{status:'accepted',payload:input}]);
  assert.equal(labels['java-language'],'Java');assert.equal(labels['java-island'],'Java');
  assert.equal(JSON.stringify(input),before);
  const duplicated=helper.prepareMindmap({...input,nodes:[...nodes,nodes[0],{node_id:'bad',label:'Trang 2'}]});
  assert.equal(duplicated.nodes.length,2);assert.equal(duplicated.omitted,2);assert.equal(duplicated.edges.length,1);
  assert.equal(helper.collapsedBranchNodes([edge,{source:'n1',target:'n0'}],new Set(['n0'])).has('n0'),false);
});

test('chunk anchors preserve source text, Python offsets and overlapping provenance after line joining',()=>{
  const raw='😀 Mạng\n máy tính. Mạng máy tính.';
  const page={page_number:1,raw_text:raw};
  const text='Mạng\n máy tính.';
  const start=2,end=start+Array.from(text).length;
  const chunk={id:'opaque"[]',text,page_from:1,page_to:1,source_spans:[{page_number:1,mapping_status:'exact',raw_start:start,raw_end:end,chunk_start:0,chunk_end:Array.from(text).length}]};
  const blocks=navigation.readerPageBlocks(page,[chunk,{...chunk,id:'overlap'}]);
  assert.equal(blocks.map(b=>b.text).join(''),raw);
  const hit=blocks.find(b=>b.chunkIds.includes(chunk.id));
  assert.equal(hit.text,text);assert.equal(hit.start,'😀 '.length);
  assert.equal(hit.chunkIds.length,2);
  const {sourceSegmentDisplayText}=load('text');
  assert.equal(blocks.map(b=>sourceSegmentDisplayText(b.text)).join(''),'😀 Mạng máy tính. Mạng máy tính.');
  for(const bad of [{...chunk,page_from:2,page_to:2},{...chunk,text:'Sai nội dung'},
    {...chunk,source_spans:[{...chunk.source_spans[0],mapping_status:'unknown'}]},
    {...chunk,source_spans:[{...chunk.source_spans[0],raw_start:1.5}]}]) {
    assert.equal(navigation.readerPageBlocks(page,[bad]).some(b=>b.chunkIds.length),false);
  }
  const node={dataset:{chunkId:chunk.id}},highlight={};
  const root={querySelector:()=>null,querySelectorAll:()=>[node]};
  assert.equal(navigation.findReaderAnchor(root,{page:1,chunkId:chunk.id}),node);
  assert.equal(navigation.findReaderAnchor(root,{page:1,chunkId:'missing'}),null);
  assert.equal(navigation.findReaderAnchor({...root,querySelector:()=>highlight},{page:1,chunkId:chunk.id}),highlight);
});

test('split-view quote navigation preserves original characters and rejects ambiguous/unavailable spans',()=>{
  const text='Trang một. Router là thiết bị\n  định tuyến. Kết thúc.';
  const range=navigation.quoteRange(text,'Router là thiết bị định tuyến.');
  assert.ok(range);
  assert.equal(text.slice(range.start,range.end),'Router là thiết bị\n  định tuyến.');
  assert.equal(navigation.quoteRange('lặp. lặp.','lặp.'),null);
  assert.equal(navigation.quoteRange(text,'Một câu chưa có trong PDF.'),null);
  assert.equal(navigation.quoteRange(text,''),null);
  assert.equal(navigation.readerPageFromSearch('?page=99',3),3);
});

test('study links round-trip exact concept/topic/card identifiers without allowing URL injection',()=>{
  const href=navigation.studyLink('doc/one','flashcards',{conceptId:'concept-a',topic:'Mạng & định tuyến',cardId:'card?x=1',review:true,start:true});
  assert.ok(href.startsWith('/documents/doc%2Fone/flashcards?'));
  const filter=navigation.studyFilterFromSearch(new URL(href,'http://localhost').search);
  assert.equal(filter.conceptId,'concept-a');assert.equal(filter.topic,'Mạng & định tuyến');
  assert.equal(filter.cardId,'card?x=1');assert.equal(filter.review,true);
  assert.equal(navigation.documentIdFromPath('/documents/doc%2Fone/quiz'),'doc/one');
  assert.equal(navigation.documentIdFromPath('/dashboard'),null);
  assert.equal(navigation.documentIdFromPath('/documents/%E0%A4/quiz'),null);
});

test('mindmap BKT mapping uses concept identity and server categories, never derives thresholds',()=>{
  const text=load('text');
  const {mapConceptMastery}=load('mindmap-display',{}, {'@/lib/text':text});
  const nodes=[{node_id:'same-name-1',concept_id:'c1'},{node_id:'same-name-2',concept_id:'c2'},{node_id:'unknown',concept_id:'missing'}];
  const records=[{concept_id:'c1',mastery:.81,mastery_category:'weak'},{concept_id:'c2',mastery:.2,mastery_category:'strong'},
    {concept_id:'missing',mastery:NaN,mastery_category:'weak'},{concept_id:'unrelated',mastery:.01,mastery_category:'weak'}];
  const map=mapConceptMastery(nodes,records);
  assert.equal(map.get('same-name-1').percent,81);assert.equal(map.get('same-name-1').category,'weak');
  assert.equal(map.get('same-name-2').category,'strong');assert.equal(map.has('unknown'),false);
  assert.equal(map.size,2);
});

test('mindmap rejects invalid mastery instead of rendering fake zero and supports Vietnamese Spotlight',()=>{
  const {mapConceptMastery,nodeMatchesSearch}=load('mindmap-display',{}, {'@/lib/text':load('text')});
  for(const value of [-.1,1.1,Infinity,'0.3',null])assert.equal(mapConceptMastery([{node_id:'n',concept_id:'c'}],[{concept_id:'c',mastery:value,mastery_category:'weak'}]).size,0);
  assert.equal(nodeMatchesSearch('Bộ định tuyến','bo dinh'),true);
  assert.equal(nodeMatchesSearch('Chuyển mạch','định tuyến'),false);
});

test('priority queue combines explicit review marks with actionable BKT without accepting unapproved cards',()=>{
  const {buildPriorityReviewQueue}=load('learning-local');
  const targets=[{document_id:'doc',concept_id:'weak',topic:'Yếu nhất',mastery:.12},{document_id:'doc',concept_id:'card-concept',topic:'Thẻ',mastery:.4}];
  const base={document_id:'doc',topic:'Thẻ cần ôn',artifact_type:'flashcard',status:'accepted',payload:{kind:'flashcard',concept_id:'card-concept'}};
  const cards=[{...base,id:'remembered'},{...base,id:'review'},{...base,id:'pending',status:'needs_review'},{...base,id:'unseen'}];
  const queue=buildPriorityReviewQueue(targets,cards,{doc:{review:'review',remembered:'remembered',pending:'review'}});
  assert.equal(queue.length,2);assert.equal(queue[0].cardId,'review');assert.equal(queue[0].mastery,.4);
  assert.equal(queue[1].conceptId,'weak');assert.equal(queue[1].cardId,undefined);
  assert.equal(buildPriorityReviewQueue([],cards,{doc:{review:'review'}})[0].mastery,null);
});

test('notes and recall marks are bounded, opt-in, account scoped and resilient to blocked storage',()=>{
  const values=new Map(), events=[];
  const localStorage={getItem:key=>values.get(key)??null,setItem:(key,value)=>values.set(key,value)};
  const helper=load('learning-local',{localStorage,window:{dispatchEvent:event=>events.push(event.type)},crypto:{randomUUID:()=> 'note-id'},Event});
  assert.equal(helper.saveQuickNote('alice',{documentId:'doc',page:2,kind:'flashcard',front:'Câu hỏi?',back:'Đoạn đã chọn.'}),true);
  assert.equal(helper.listQuickNotes('alice','doc').length,1);
  assert.equal(helper.listQuickNotes('bob','doc').length,0);
  assert.equal(helper.listQuickNotes('alice','other-doc').length,0);
  assert.equal(helper.saveQuickNote('alice',{documentId:'doc',page:0,kind:'note',front:'',back:'text'}),false);
  assert.equal(helper.saveQuickNote('alice',{documentId:'doc',page:1,kind:'flashcard',front:'',back:'text'}),false);
  assert.equal(helper.saveDeckMarks('alice','doc',{card:'review'}),true);
  assert.equal(helper.listDeckMarks('alice','doc').card,'review');
  assert.equal(helper.listDeckMarks('bob','doc').card,undefined);
  values.set('edumind:personal-notes:alice:v1','[{"kind":"flashcard","front":"corrupt"}]');
  assert.equal(helper.listQuickNotes('alice').length,0);
  localStorage.setItem=()=>{throw new Error('blocked');};
  assert.equal(helper.saveQuickNote('alice',{documentId:'doc',page:1,kind:'note',front:'',back:'text'}),false);
  assert.ok(events.includes('edumind:study-local-changed'));
});

test('retrieval AbortSignal reaches both indexing and source search through the deadline transport',async()=>{
  const seen=[];
  const {api}=load('api',{Headers,URLSearchParams,FormData,process:{env:{}},fetch:async(url,options)=>{
    seen.push({url,signal:options.signal});return new Response(JSON.stringify(url.endsWith('/index')?{status:'indexed'}:{context:{passages:[]}}));
  }},{'@/lib/ai-errors':load('ai-errors'),'@/lib/api-transport':load('api-transport')});
  const controller=new AbortController();
  await api.searchChunks('@browser-session','doc','định tuyến',controller.signal);
  assert.equal(seen.length,2);assert.ok(seen.every(request=>request.signal instanceof AbortSignal));
  assert.ok(seen[0].url.includes('/doc/index'));assert.ok(seen[1].url.endsWith('/retrieval/search'));
});

test('highlight controls have modal/Escape semantics and separate local notes from verified AI',()=>{
  const dialog=source('components/study-dialog.tsx'), reader=source('components/document-reader.tsx');
  assert.match(dialog,/showModal\(\)/);assert.match(dialog,/onCancel/);assert.match(dialog,/opener.focus/);
  assert.match(reader,/selected.toString\(\).trim\(\).length <= 15/);
  assert.match(reader,/persistProgress && user\?\.id/);
  assert.match(source('components/quick-note-dialog.tsx'),/không cập nhật BKT/);
  assert.match(source('components/study-provider.tsx'),/event.ctrlKey \|\| event.metaKey/);
  assert.match(source('components/learning-mindmap.tsx'),/mapConceptMastery\(meaningful, study.mastery\)/);
});
