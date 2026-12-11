import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import vm from 'node:vm';
const ts=createRequire(import.meta.url)('typescript');
const src=path=>readFileSync(new URL(`../${path}`,import.meta.url),'utf8');
const js=ts.transpileModule(src('components/token-savings.tsx'),{compilerOptions:{module:ts.ModuleKind.CommonJS,jsx:ts.JsxEmit.ReactJSX}}).outputText;
const context={module:{exports:{}},require:()=>({})};context.exports=context.module.exports;vm.runInNewContext(js,context);
test('cache event rate handles empty/unmeasured data and does not equate provider cached tokens with saved tokens',()=>{
  const {cacheHitRate}=context.module.exports;
  assert.equal(cacheHitRate(),null);assert.equal(cacheHitRate({generation_calls:4}),null);
  assert.equal(cacheHitRate({cache_hits:0,generation_calls:0}),null);
  assert.equal(cacheHitRate({cache_hits:2,generation_calls:6}),.25);
  assert.equal(cacheHitRate({cache_hits:0,generation_calls:6}),0);
  assert.equal(cacheHitRate({cache_hits:-1,generation_calls:6}),null);
  assert.equal(cacheHitRate({cache_hits:Infinity,generation_calls:6}),null);
  assert.match(src('components/token-savings.tsx'),/Token tiết kiệm: chưa đo/);
  assert.match(src('components/document-v2-lab.tsx'),/<TokenSavings\/>/);
});
test('compact controls retain page/zoom/search and expose decorative motion without mutating content',()=>{
  const reader=src('components/document-reader.tsx'),nav=src('components/motion-nav.tsx');
  for(const label of ['Số trang','Thu nhỏ PDF','Phóng to PDF','Tìm và tô sáng từ khóa trong văn bản trang'])assert.ok(reader.includes(label));
  assert.match(nav,/aria-hidden="true"/);assert.match(nav,/LayoutGroup/);assert.match(nav,/layoutId=\{pillId\}/);
  assert.doesNotMatch(nav,/ResizeObserver|MutationObserver/);
  const swipe=src('components/swipe-card.tsx');assert.match(swipe,/useLibraryMotion/);assert.match(swipe,/onPointerCancel/);
  assert.match(src('app/documents/page.tsx'),/uploadFile\(event.dataTransfer.files\[0\]\)/);
});
