import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
const file = name => readFileSync(new URL(`../${name}`,import.meta.url),'utf8');

test('AI v2 preview has isolated tab and authenticated owner-scoped API routes', () => {
  const detail=file('components/document-detail.tsx');
  const route=file('app/documents/[id]/[section]/page.tsx');
  const api=file('lib/api.ts');
  assert.match(detail, /section === "ai-v2"/);
  assert.match(route, /"ai-v2"/);
  for(const name of ['v2DocumentStatus','v2Jobs','v2Preparations','v2SubmitJob','v2Artifacts','v2QuizSubmit','v2QuizResult']) {
    assert.ok(api.includes(name),`Missing API ${name}`);
  }
  assert.match(api, /Idempotency-Key/);
  assert.match(api, /credentials: "include"/);
});

test('AI v2 UI requires explicit consent and never auto-sends Gemini job', () => {
  const component=file('components/document-v2-lab.tsx');
  assert.match(component,/!consent/);
  assert.match(component,/crypto\.randomUUID\(\)/);
  assert.match(component,/sessionStorage\.setItem/);
  assert.match(component,/jobType !== "document_preflight"/);
  assert.match(component,/status\?\.generation_enabled/);
  assert.match(component,/status\?\.preparation_enabled/);
  assert.match(component,/quality gate|Quality Gate/i);
  assert.doesNotMatch(component,/setInterval\([^)]*addJob/);
});

test('v2 MCQ has server submission, not local grading or answer key from a pre-submit payload', () => {
  const component=file('components/document-v2-lab.tsx');
  const api=file('lib/api.ts');
  assert.match(component,/api\.v2QuizSubmit/);
  assert.match(component,/api\.v2QuizResult/);
  assert.match(component,/allMcq/);
  assert.match(component,/bkt|BKT/);
  assert.doesNotMatch(component,/api\.submitQuiz\(/);
  assert.match(api,/\/quiz\/submit/);
});
