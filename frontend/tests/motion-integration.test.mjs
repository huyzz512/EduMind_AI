import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import vm from 'node:vm';

const require = createRequire(import.meta.url);
const ts = require('typescript');
const source = name => readFileSync(new URL(`../${name}`, import.meta.url), 'utf8');
function load(name, globals = {}, dependencies = {}) {
  const js = ts.transpileModule(source(`lib/${name}.ts`), { compilerOptions: {
    module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022,
  }}).outputText;
  const context = { module: { exports: {} }, Error, AbortController, setTimeout, clearTimeout,
    require: id => { assert.ok(id in dependencies, `Unexpected dependency ${id}`); return dependencies[id]; }, ...globals };
  context.exports = context.module.exports;
  vm.runInNewContext(js, context);
  return context.module.exports;
}

test('request deadline aborts a slow body and never automatically repeats a mutation', async () => {
  const { withRequestDeadline } = load('api-transport');
  let calls = 0, aborted = false;
  await assert.rejects(withRequestDeadline(signal => {
    calls++;
    return new Promise((_, reject) => signal.addEventListener('abort', () => {
      aborted = true;
      reject(new DOMException('aborted', 'AbortError'));
    }));
  }, undefined, 5), error => error.name === 'TimeoutError' && /làm mới trạng thái/.test(error.message));
  assert.equal(calls, 1);
  assert.equal(aborted, true);
});

test('request cancellation keeps AbortError; a successful request clears its deadline', async () => {
  const timers = new Map();
  const { withRequestDeadline } = load('api-transport', {
    setTimeout: fn => { timers.set(1, fn); return 1; }, clearTimeout: id => timers.delete(id),
  });
  assert.equal(await withRequestDeadline(async () => 42), 42);
  assert.equal(timers.size, 0);
  const controller = new AbortController();
  const result = withRequestDeadline(signal => new Promise((_, reject) => {
    signal.addEventListener('abort', () => reject(new DOMException('user left', 'AbortError')));
  }), controller.signal);
  controller.abort();
  await assert.rejects(result, error => error.name === 'AbortError');
  assert.equal(timers.size, 0);
});

test('polls never overlap, pause in a hidden tab, resume on visibility and stop on disposal', async () => {
  let id = 0, calls = 0, resolveRead;
  const timers = new Map(), listeners = new Map();
  const document = { visibilityState: 'visible', addEventListener: (n, fn) => listeners.set(n, fn), removeEventListener: n => listeners.delete(n) };
  const { startVisiblePolling } = load('polling', {
    document, setTimeout: fn => { timers.set(++id, fn); return id; }, clearTimeout: key => timers.delete(key),
  });
  const tick = () => { const [key, fn] = timers.entries().next().value; timers.delete(key); fn(); };
  const flush = () => new Promise(resolve => setImmediate(resolve));
  const stop = startVisiblePolling(() => { calls++; return new Promise(resolve => { resolveRead = resolve; }); }, 4000);
  tick();
  assert.equal(calls, 1);
  assert.equal(timers.size, 0);
  listeners.get('visibilitychange')();
  assert.equal(calls, 1, 'visibility changes cannot overlap a running read');
  resolveRead(); await flush();
  document.visibilityState = 'hidden'; listeners.get('visibilitychange')();
  assert.equal(timers.size, 0);
  document.visibilityState = 'visible'; listeners.get('visibilitychange')();
  assert.equal(calls, 2);
  stop(); resolveRead(); await flush();
  assert.equal(timers.size, 0);
  assert.equal(listeners.size, 0);
});

test('a failed status GET remains eligible for a later poll', async () => {
  const timers = new Map(); let id = 0, calls = 0;
  const { startVisiblePolling } = load('polling', {
    document: { visibilityState: 'visible', addEventListener() {}, removeEventListener() {} },
    setTimeout: fn => { timers.set(++id, fn); return id; }, clearTimeout: key => timers.delete(key),
  });
  const stop = startVisiblePolling(async () => { calls++; throw new Error('offline'); }, 4000);
  const [key, fn] = timers.entries().next().value; timers.delete(key); fn();
  await new Promise(resolve => setImmediate(resolve));
  assert.equal(calls, 1);
  assert.equal(timers.size, 1);
  stop();
});

test('branch collapse uses only graph descendants and handles cyclic sourced relations', () => {
  const text = load('text');
  const { collapsedBranchNodes } = load('mindmap-display', {}, { '@/lib/text': text });
  const edges = [{source:'root',target:'a'}, {source:'a',target:'b'}, {source:'b',target:'a'}, {source:'root',target:'other'}];
  assert.deepEqual([...collapsedBranchNodes(edges, new Set(['a']))], ['b']);
  assert.deepEqual([...collapsedBranchNodes(edges, new Set(['root']))].sort(), ['a','b','other']);
  assert.equal(collapsedBranchNodes(edges, new Set()).size, 0);
});

test('API preserves provider-specific 503 and trace while translating structured worker errors', async () => {
  const errors = load('ai-errors'), transport = load('api-transport');
  const { api } = load('api', {
    Headers, URLSearchParams, FormData, process: { env: {} },
    fetch: async () => new Response(JSON.stringify({ detail: { code: 'provider_authentication', message: 'PRIVATE-UPSTREAM' } }), {
      status: 503, headers: { 'X-Request-ID': 'trace-one' },
    }),
  }, { '@/lib/ai-errors': errors, '@/lib/api-transport': transport });
  await assert.rejects(api.v2DocumentStatus('@browser-session', 'doc-id'), error => {
    assert.equal(error.status, 503);
    assert.match(error.message, /OpenAI từ chối xác thực/);
    assert.doesNotMatch(error.message, /PRIVATE-UPSTREAM/);
    assert.equal(error.message.split('trace-one').length - 1, 1);
    return true;
  });
});

test('UI keeps reduced-motion support, server grading, accessible faces and truthful pipeline steps', () => {
  const css = source('app/globals.css'), deck = source('components/document-flashcard-deck.tsx');
  assert.match(css, /prefers-reduced-motion: reduce/);
  assert.match(css, /animation: none !important; transition: none !important/);
  assert.match(css, /transform-style: preserve-3d/);
  assert.match(css, /backface-visibility: hidden/);
  assert.match(source('components/swipe-card.tsx'), /onDragEnd/);
  assert.match(source('components/swipe-card.tsx'), /onPointerCancel/);
  assert.match(deck, /aria-label=\{`\$\{flipped \? activeCard.payload.back/);
  assert.match(source('components/document-reader.tsx'), /reduced \? "auto" : "smooth"/);
  assert.match(source('components/document-quiz.tsx'), /api.submitQuiz/);
  assert.match(source('components/document-quiz.tsx'), /<MasteryBar value=\{a.mastery_next\}/);
  assert.match(source('components/pipeline-stepper.tsx'), /job.stage/);
  assert.doesNotMatch(source('components/pipeline-stepper.tsx'), /setInterval|Math.random/);
});
