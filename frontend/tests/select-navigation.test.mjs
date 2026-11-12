import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {createRequire} from 'node:module';
import vm from 'node:vm';
const require=createRequire(import.meta.url),ts=require('typescript');
function load(file){const context={module:{exports:{}}};context.exports=context.module.exports;
  vm.runInNewContext(ts.transpileModule(readFileSync(new URL(file,import.meta.url),'utf8'),
    {compilerOptions:{module:ts.ModuleKind.CommonJS,target:ts.ScriptTarget.ES2017}}).outputText,context);return context.module.exports;}
const {nextEnabled,searchOption,selectPosition}=load('../lib/select-navigation.ts');
const {documentMatchesStatus}=load('../lib/document-filters.ts');
const options=[{value:'all',label:'Tất cả'},{value:'disabled',label:'Đang tải',disabled:true},
  {value:'active',label:'Đang xử lý'},{value:'ready',label:'Đã xử lý'},{value:'ocr',label:'Cần OCR'}];

test('listbox navigation wraps and skips disabled values',()=>{
  assert.equal(nextEnabled(options,0,1),2);assert.equal(nextEnabled(options,0,-1),4);
  assert.equal(nextEnabled(options,4,1),0);assert.equal(nextEnabled([],0,1),-1);
  assert.equal(nextEnabled([{value:'none',label:'None',disabled:true}],0,1),-1);
});
test('typeahead matches Vietnamese accents and cycles repeated letters',()=>{
  assert.equal(searchOption(options,'dang',0),2);assert.equal(searchOption(options,'đã',0),3);
  assert.equal(searchOption(options,'dd',2),3);assert.equal(searchOption(options,'c',3),4);
  assert.equal(searchOption(options,'không có',0),-1);
});
test('dropdown flips above the trigger near viewport bottom and stays within mobile width',()=>{
  const position=selectPosition({left:280,top:550,bottom:594,width:280},390,650);
  assert.equal(position.placement,'top');assert.ok(position.left>=12);
  assert.ok(position.left+position.width<=378);assert.ok(position.maxHeight<=320);
  const below=selectPosition({left:20,top:80,bottom:124,width:270},390,844);
  assert.equal(below.placement,'bottom');assert.equal(below.top,132);
});
test('processing filter uses document states and keeps completed, OCR and failure separate',()=>{
  for(const status of ['processing','queued','running'])assert.equal(documentMatchesStatus(status,'processing'),true);
  for(const status of ['uploaded','processed','failed','needs_ocr'])assert.equal(documentMatchesStatus(status,'processing'),false);
  assert.equal(documentMatchesStatus('completed','processed'),true);
  assert.equal(documentMatchesStatus('needs_ocr','needs_ocr'),true);
  assert.equal(documentMatchesStatus('failed','all'),true);
});
