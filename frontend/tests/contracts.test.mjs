// Tests WITHOUT npm dependencies; these check API contract wiring statically.
// Functional browser/integration verification must still run with Backend in Windows.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync, existsSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { resolve, dirname } from 'node:path';
const root = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const src = (file) => readFileSync(resolve(root, file), 'utf8');

test('public and private Next routes exist', () => {
  for (const route of ['app/page.tsx','app/login/page.tsx','app/register/page.tsx','app/documents/page.tsx','app/documents/[id]/page.tsx']) {
    assert.ok(existsSync(resolve(root, route)), route);
  }
});

test('FastAPI auth endpoints and form fields match backend Bước 4', () => {
  const api = src('lib/api.ts');
  for (const path of ['/auth/register', '/auth/login', '/auth/me']) assert.ok(api.includes(path));
  assert.ok(api.includes('username: email'));
  assert.ok(api.includes('application/x-www-form-urlencoded'));
});

test('PDF API paths and form-data field match Bước 5', () => {
  const api = src('lib/api.ts');
  for (const path of ['/documents/upload', '/pages', '/chunks', '/jobs/']) assert.ok(api.includes(path), path);
  assert.match(api, /form\.append\("file", file\)/);
  assert.ok(!api.includes('multipart/form-data'), 'Never set multipart/form-data content type explicitly');
});

test('JWT lives in React state, not browser storage', () => {
  const auth = src('components/auth-provider.tsx');
  assert.match(auth, /useState<string \| null>\(null\)/);
  assert.ok(!auth.includes('localStorage.setItem'));
  assert.ok(!auth.includes('sessionStorage.setItem'));
});

test('frontend env is only a public API base URL', () => {
  const env = src('.env.local.example');
  assert.ok(env.includes('NEXT_PUBLIC_API_BASE_URL='));
  assert.ok(!env.includes('DATABASE_URL='));
  assert.ok(!env.includes('JWT_SECRET_KEY='));
});

test('Step 7 pgvector API and source-only UI are wired', () => {
  const api = src('lib/api.ts');
  assert.ok(api.includes('/retrieval/search'));
  assert.ok(api.includes('/retrieval/documents/'));
  const ui = src('components/document-retrieval.tsx');
  assert.ok(ui.includes('embedding_mode'));
  assert.ok(ui.includes('không phải BGE-M3') || ui.includes('KHÔNG phải BGE-M3'));
  assert.ok(src('components/document-detail.tsx').includes('DocumentRetrieval'));
});

test('Step 8 learning UI is connected and never shows unapproved payloads', () => {
  const api = src('lib/api.ts');
  assert.ok(api.includes('/learning/documents/'));
  assert.ok(api.includes('/generate'));
  assert.ok(api.includes('/artifacts'));
  const component = src('components/document-learning.tsx');
  assert.ok(component.includes('item.status !== "accepted"'));
  assert.ok(component.includes('fixture_test'));
  assert.ok(src('components/document-detail.tsx').includes('DocumentLearning'));
  assert.ok(src('components/learning-mindmap.tsx').includes('@xyflow/react'));
});
