import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {createRequire} from 'node:module';
import vm from 'node:vm';
const ts=createRequire(import.meta.url)('typescript');
const source=name=>readFileSync(new URL(`../${name}`,import.meta.url),'utf8');
function load(name,dependencies={}) {
  const module={exports:{}};
  vm.runInNewContext(ts.transpileModule(source(`lib/${name}.ts`),{compilerOptions:{module:ts.ModuleKind.CommonJS,target:ts.ScriptTarget.ES2022}}).outputText,
    {module,exports:module.exports,require:id=>{assert.ok(id in dependencies,id);return dependencies[id];}});
  return module.exports;
}
const text=load('text');
test('PDF presentation removes broken labels, joins soft lines and preserves headings/bullets',()=>{
  const raw='Chương 1: Học tập\n\n▯T:\nwe\ndo\nin\nthe right way\n\n• Dòng thứ nhất\n• Dòng thứ hai\n\uE100□■�';
  const display=text.sourceDisplayText(raw);
  assert.ok(display.includes('we do in the right way'));
  assert.ok(display.startsWith('Chương 1: Học tập\n\n'));
  assert.ok(display.includes('• Dòng thứ nhất\n\n• Dòng thứ hai'));
  assert.doesNotMatch(display,/[\uE000-\uF8FF\uFFFD▯□■]/u);
  assert.ok(raw.includes('▯T:')); // Original citation input is untouched.
});
test('topic suggestions reject broken glyphs, generic images and detached symbolic labels',()=>{
  const topics=load('topic-suggestions',{'@/lib/ai-errors':{}});
  const values=topics.mergeTopicSuggestions(['▯T: Router','\uE123Hello','� broken','bức ảnh','hình ảnh','slide','? + =','ab','T: P: E:','Bộ định tuyến']);
  assert.deepEqual([...values],['Bộ định tuyến']);
});
test('Quiz strips transport labels without changing legitimate wording',()=>{
  for(const prefix of ['opt_a. ','opt_b. ','opt-1. ','A. ','D) '])assert.equal(text.cleanQuizOption(prefix+'Router'), 'Router');
  assert.equal(text.cleanQuizOption('A router forwards packets.'),'A router forwards packets.');
  assert.equal(text.cleanQuizOption('Vitamin A. Essential nutrient'),'Vitamin A. Essential nutrient');
});
test('duplicate grouping maps reordered option ids and preserves all submission records',()=>{
  const {groupQuizQuestions,groupedSelection}=load('quiz-display',{'@/lib/text':text});
  const q=(id,stem,options)=>({item_id:id,question_text:stem,options:options.map(([option_id,text])=>({option_id,text}))});
  const original=q('one','Router là gì?',[['a','opt_a. Thiết bị mạng'],['b','A. Phần mềm']]);
  const duplicate=q('two','Router  là gì?',[['x','Phần mềm'],['y','Thiết bị mạng']]);
  const groups=groupQuizQuestions([original,duplicate,q('negation','Router KHÔNG là gì?', [['a','Thiết bị mạng'],['b','Phần mềm']])]);
  assert.equal(groups.length,2);
  assert.deepEqual({...groupedSelection(groups,'one','a')},{one:'a',two:'y'});
  assert.equal(groupQuizQuestions([original,q('different','Router là gì?',[['a','Khác'],['b','Phần mềm']])]).length,2);
});
test('header opens recent document dropdown; mobile/library retain submit and URL synchronization',()=>{
  const shell=source('components/site-shell.tsx'),library=source('app/documents/page.tsx');
  assert.ok(shell.includes('header-mobile-search'));
  assert.match(shell,/searchOpen&&<div id="edm-search-results"/);
  assert.match(shell,/aria-expanded=\{searchOpen\}/);
  assert.match(shell,/\.slice\(0,6\),\[search,docs\]\)/);
  assert.doesNotMatch(shell,/<kbd[^>]*>Ctrl K<\/kbd>/);
  assert.doesNotMatch(shell,/paletteInitialMode|Ctrl hoặc Cmd K|⌘\/Ctrl K/);
  assert.doesNotMatch(shell,/edm-search-submit/);
  assert.match(shell,/header-icon-btn lg:hidden" aria-label="Mở tìm kiếm nhanh/);
  assert.match(shell,/<button className="btn-primary" type="submit" aria-label="Tìm kiếm"/);
  assert.match(library,/<button type="submit" className="btn-primary min-h-10 shrink-0 rounded-xl px-3.5"/);
  assert.doesNotMatch(shell,/<kbd[^>]*>Enter<\/kbd>/);
  assert.ok(library.includes('commitSearch(search)'));
  assert.ok(library.includes('onClick={() => commitSearch("")}>Xóa'));
  assert.ok(library.includes('searchParams.get("search")'));
  assert.ok(shell.includes('max-w-6xl'));
});
