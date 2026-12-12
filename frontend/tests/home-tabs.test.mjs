import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { createRequire } from 'node:module';
import vm from 'node:vm';
const root = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const source = name => readFileSync(resolve(root,name), 'utf8');
const require = createRequire(import.meta.url);
const js = require('typescript').transpileModule(source('lib/text.ts'), {compilerOptions: {module: 1, target: 9}}).outputText;
const runtime = {exports:{}};
vm.runInNewContext(js, runtime, {filename:'lib/text.ts'});
const { displayKeyPoints } = runtime.exports;

test('home shows separate member and guest views based on auth state', () => {
  const code = source('app/page.tsx');
  assert.match(code, /function GuestHome\(/);
  assert.match(code, /function MemberHome\(/);
  assert.match(code, /if \(token && user\) return <MemberHome/);
  assert.match(code, /api\.studentDashboard\(token/);
  assert.match(code, /api\.listDocuments\(token/);
  assert.match(code, /return <GuestHome\/>/);
});

test('document workspace routes remain authenticated and separate features', () => {
  const code = source('components/document-detail.tsx');
  const route = source('app/documents/[id]/[section]/page.tsx');
  for (const section of ['reader','summary','flashcards','mindmap','quiz','sources']) {
    assert.ok(code.includes(`section === "${section}"`));
  }
  assert.match(code, /<AuthGuard>/);
  assert.match(route, /notFound\(\)/);
  assert.match(route, /"summary", "flashcards", "mindmap", "quiz", "sources"/);
  assert.match(code, /fixedKind="summary"/);
  assert.match(code, /<DocumentFlashcardDeck/);
  assert.ok(source("components/document-flashcard-deck.tsx").includes("item.status === \"accepted\""));
  assert.match(code, /<DocumentMindmap/);
  assert.match(source("components/document-mindmap-overview.tsx"), /fixedKind="mindmap"/);
});

test('key points hide fragmented headings and malformed PDF snippets', () => {
  const points = displayKeyPoints([
    'EduMind AI Platform',
    'khoa',
    '2',
    'Phiên bản: v2.',
    'Ngày cập nhật: 19/10/2026.',
    'Nền tảng Data-Centric AI tự động xây dựng hệ thống học tập tương tác và cá nhân hóa từ tài liệu giáo',
    'Tài liệu cung cấp kiến thức.',
    'Tài liệu cung cấp\nkiến thức.',
  ]);
  assert.deepEqual([...points], ['Tài liệu cung cấp kiến thức.']);
});

test('learning page paginates and filters by selected artifact type', () => {
  const code = source('components/document-learning.tsx');
  assert.match(code, /item\.artifact_type === activeKind/);
  assert.match(code, /filteredItems\.slice/);
  assert.match(code, /Tạo và xem/);
  assert.match(code, /Trang trước/);
  assert.match(code, /Trang sau/);
  assert.match(code, /item\.status !== "accepted"/);
});
