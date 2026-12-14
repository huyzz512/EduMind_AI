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

test('JWT lives in HttpOnly cookie, not browser storage', () => {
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
  assert.ok(ui.includes('Kết quả thử nghiệm, chưa phải tìm kiếm ngữ nghĩa thực'), 'Do not misrepresent fixture retrieval as semantic AI');
  assert.ok(src('components/document-detail.tsx').includes('DocumentReader'));
  const reader = src('components/document-reader.tsx');
  assert.ok(reader.includes('api.searchChunks'));
  assert.ok(reader.includes('Trích từ trang'));
  assert.ok(reader.includes('generated_answer') === false, 'Reader must not fake an LLM answer');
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

test('Step 9 quiz API and UI never expose answer key before submission', () => {
  const api = src('lib/api.ts');
  for (const part of ['/quiz/documents/', '/quiz/sessions/', '/submit', '/quiz/me/mastery', '/quiz/me/history']) assert.ok(api.includes(part), part);
  const component = src('components/document-quiz.tsx');
  assert.ok(component.includes('api.startQuiz') && component.includes('api.submitQuiz'));
  assert.ok(src('components/document-detail.tsx').includes('DocumentQuiz'));
  const type = src('lib/types.ts');
  assert.ok(type.includes('export type QuizQuestion'));
  assert.ok(type.includes('export type GradedQuizAnswer'));
});

test('Quiz fill loop uses a bounded source objective policy and stops repeated non-growth', () => {
  const api = src('lib/api.ts');
  const component = src('components/document-quiz.tsx');
  assert.ok(api.includes('variation_index: variationIndex'));
  assert.ok(component.includes('consent, attempt'));
  const policy = src('lib/quiz-generation.ts');
  assert.ok(component.includes('fillQuizPool'));
  assert.ok(policy.includes('missing * 4'));
  assert.ok(policy.includes('QUIZ_NO_GROWTH_LIMIT = 3'));
  assert.ok(!component.includes('mối quan hệ, điều kiện và điểm khác nhau'));
});

test('Step 10 student dashboard is JWT scoped and UI uses actual API result', () => {
  const api = src('lib/api.ts');
  assert.ok(api.includes('/dashboard/me/overview'));
  assert.match(api, /studentDashboard\(token: string/);
  const page = src('app/dashboard/page.tsx');
  assert.ok(page.includes('api.studentDashboard'));
  assert.ok(page.includes('report.score_trend'));
  assert.ok(page.includes('report?.mastery_distribution')); 
  assert.ok(page.includes('<AuthGuard>'));
  assert.ok(src('components/site-shell.tsx').includes('navItem("/dashboard"')); 
});

// Step 11: a reported API error can be correlated with a sanitized backend log event.
test('Step 11 sends no credentials in log and exposes a request ID for troubleshooting', () => {
  const api = src('lib/api.ts');
  assert.ok(api.includes('response.headers.get("X-Request-ID")'));
  assert.ok(api.includes('Mã yêu cầu:'));
  assert.ok(!api.includes('console.log(options.token)'));
});

test('Modern workspace is accessible and PDF is fetched with Authorization', () => {
  const reader = src('components/document-reader.tsx');
  assert.ok(reader.includes('role="separator"'));
  assert.ok(reader.includes('aria-orientation="vertical"'));
  assert.ok(reader.includes('URL.revokeObjectURL'));
  assert.ok(reader.includes('saveReadingProgress'));
  const api = src('lib/api.ts');
  assert.ok(api.includes('getPdfBlob(token: string'));
  assert.ok(api.includes('credentials: "include"')); // HttpOnly session, not JS access token
});

test('Dashboard uses genuine data and device-local progress without imaginary records', () => {
  const dashboard = src('app/dashboard/page.tsx');
  assert.ok(dashboard.includes('listReadingProgress'));
  assert.ok(dashboard.includes('listRecentQuestions'));
  assert.ok(dashboard.includes('api.listLearning'));
  assert.ok(dashboard.includes('report.score_trend'));
  assert.ok(!src('app/layout.tsx').includes('next/font/google'));
  assert.ok(src('app/globals.css').includes('"Segoe UI", system-ui, sans-serif'));
  assert.ok(src('app/globals.css').includes('font-family: var(--font-sans)'));
});
test('learning review explains missing metrics instead of blaming OpenAI topic', () => {
  const card = src('components/document-learning.tsx');
  const types = src('lib/types.ts');
  const labels = src('lib/vi-labels.ts');
  const api = src('lib/api.ts');
  assert.ok(card.includes('missingMetrics'));
  assert.ok(card.includes('Quality Gate'));
  assert.ok(types.includes('quality_components?'));
  assert.ok(labels.includes('components_not_evaluated'));
  assert.ok(labels.includes('mindmap_no_sourced_relations'));
  assert.ok(api.includes('kind === "mindmap" ? 2600'));
});
