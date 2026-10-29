import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, join, resolve } from 'node:path';
import { createRequire } from 'node:module';
import vm from 'node:vm';
const root = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const load = p => readFileSync(join(root,p),'utf8');
// TypeScript is already a Next.js devDependency. These tests evaluate the real helper.
const require = createRequire(import.meta.url);
function textHelper() {
  const ts = require('typescript');
  const javascript = ts.transpileModule(load('lib/text.ts'), {
    compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022 }
  }).outputText;
  const context = { exports: {}, module: { exports: {} } };
  context.exports = context.module.exports;
  vm.runInNewContext(javascript, context, { filename:'text.ts' });
  return context.module.exports;
}
test('joins a PDF soft line without changing facts', () => {
  const text = textHelper();
  assert.equal(text.readableSentence('Nội dung học\n tập từ PDF'), 'Nội dung học tập từ PDF');
  assert.equal(text.readableSentence('Đọc dữ-\nliệu'), 'Đọc dữliệu');
});
test('key points drop only duplicate/page markers, and long text breaks at sentence boundaries', () => {
  const text = textHelper();
  assert.deepEqual([...text.displayKeyPoints(['   ', 'Trang 2 / 2', 'Tài liệu cung cấp\nkiến thức.', 'Tài liệu cung cấp\nkiến thức.'])], ['Tài liệu cung cấp kiến thức.']);
  const paragraphs = text.readableParagraphs('Kiến thức hữu ích trong PDF. Học liệu được lưu vào hệ thống. Nội dung dựa vào tài liệu.', 35);
  assert.equal(paragraphs.join(' '), 'Kiến thức hữu ích trong PDF. Học liệu được lưu vào hệ thống. Nội dung dựa vào tài liệu.');
});
test('summary display translates fixture title prefix only', () => {
  const text = textHelper();
  assert.equal(text.displaySummaryTitle('Source summary: Kiến thức PDF'), 'Tóm tắt: Kiến thức PDF');
  assert.equal(text.displaySummaryTitle('Mạng máy tính'), 'Mạng máy tính');
});
test('keypoint layout uses paragraph cards and semantic light/dark tokens', () => {
  const ui = load('components/document-learning.tsx');
  const css = load('app/globals.css');
  assert.ok(ui.includes('displayKeyPoints(data.key_points)'));
  assert.ok(ui.includes('edm-keypoint-text'));
  assert.ok(ui.includes('readableParagraphs(point, 260)'));
  assert.ok(ui.includes('edm-learning-form'));
  assert.ok(css.includes('html.dark {'));
  assert.ok(css.includes('--surface-2:'));
  assert.ok(css.includes('--text:'));
  assert.ok(css.includes('.edm-learning-form { background: rgb(var(--surface-2))'));
  assert.ok(css.includes('.edm-learning-card-header { background: rgb(var(--surface-2))'));
  assert.ok(css.includes('.edm-keypoint-text { color: rgb(var(--text))'));
});
