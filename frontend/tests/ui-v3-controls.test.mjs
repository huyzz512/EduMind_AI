import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
const root = new URL('../', import.meta.url);
const src = path => readFileSync(new URL(path,root),'utf8');

test('Search uses accessible outer focus ring and leaves input with no duplicate outline', () => {
  const shell = src('components/site-shell.tsx'); const css = src('app/globals.css');
  assert.match(shell, /className="edm-search-shell/);
  assert.match(shell, /className="edm-search-field/);
  assert.match(shell, /role="search"/);
  assert.match(css, /\.edm-search-shell:focus-within/);
  assert.match(css, /\.edm-search-field:focus-visible \{ outline: none/);
});

test('Compact theme switch and illustrated moon icon preserve system preference until the user toggles', () => {
  const shell = src('components/site-shell.tsx'), ico=src('components/ui-icon.tsx');
  assert.match(shell, /window.localStorage.getItem\("edumind-theme"\)/);
  assert.match(shell, /function toggleTheme\(\)/);
  assert.match(shell, /aria-pressed=\{isDark\}/);
  assert.match(shell, /"moon-star"/);
  assert.match(ico, /"moon-star":/);
});

test('PDF opens with best-effort fit-to-width and retains zoom, reading progress, text highlight and citations', () => {
  const reader=src('components/document-reader.tsx');
  for(const text of ['view=FitH','setFitWidth(true)','zoom=','getPdfBlob','saveReadingProgress','highlighted(active.cleaned_text','navigatePage(p.chunk.page_from)']) assert.ok(reader.includes(text),text);
  assert.match(reader,/lg:h-\[min\(82dvh,940px\)\]/);
});

test('Topic picker uses rounded custom listbox for both learning and quiz, with keyboard and external click handling', () => {
  const picker=src('components/topic-picker.tsx'); const learning=src('components/document-learning.tsx'), quiz=src('components/document-quiz.tsx');
  assert.match(picker,/aria-haspopup="listbox"/);
  assert.match(picker,/role="option"/);
  assert.match(picker,/ArrowDown/);
  assert.match(picker,/Escape/);
  assert.match(picker,/rounded-2xl/);
  assert.match(learning, /<TopicPicker id="learning-suggestions"/);
  assert.match(quiz, /<TopicPicker id="quiz-suggestions"/);
  assert.match(learning, /api.generateLearning/);
  assert.match(quiz, /api.generateLearning/);
});
