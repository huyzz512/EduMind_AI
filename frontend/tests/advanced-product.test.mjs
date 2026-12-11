import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import vm from 'node:vm';
const require = createRequire(import.meta.url), ts = require('typescript');
const source = name => readFileSync(new URL(`../${name}`, import.meta.url), 'utf8');
function load(name, globals = {}, dependencies = {}) {
  const context = { module: { exports: {} }, Error, URLSearchParams, AbortController, setTimeout, clearTimeout,
    require: id => { assert.ok(id in dependencies, `Unexpected dependency ${id}`); return dependencies[id]; }, ...globals };
  context.exports = context.module.exports;
  vm.runInNewContext(ts.transpileModule(source(`lib/${name}.ts`), { compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022 } }).outputText, context);
  return context.module.exports;
}

test('SM-2 schedules 1, 6 and multiplied days; a lapse resets repetitions and respects minimum ease', () => {
  const { sm2Review } = load('learning-local');
  const now = new Date('2026-12-11T05:00:00Z');
  const one = sm2Review(undefined, true, now);
  assert.equal(one.interval, 1); assert.equal(one.easeFactor, 2.5); assert.equal(one.repetitions, 1);
  const two = sm2Review(one, true, now), three = sm2Review(two, true, now);
  assert.equal(two.interval, 6); assert.equal(three.interval, 15);
  assert.equal(three.nextReviewAt, '2026-12-26T05:00:00.000Z');
  let lapse = sm2Review(three, false, now);
  assert.equal(lapse.repetitions, 0); assert.equal(lapse.interval, 1); assert.ok(lapse.easeFactor < 2.5);
  for (let i = 0; i < 20; i++) lapse = sm2Review(lapse, false, now);
  assert.equal(lapse.easeFactor, 1.3);
  assert.equal(sm2Review(lapse, true, now).interval, 1);
});

test('due today includes unseen/overdue/today, excludes tomorrow and keeps user/document storage isolated', () => {
  const values = new Map(), events = [];
  const storage = { getItem: key => values.get(key) ?? null, setItem: (key, value) => values.set(key, value) };
  const helper = load('learning-local', { localStorage: storage, window: { dispatchEvent: event => events.push(event.type) }, Event });
  const now = new Date(2026, 11, 11, 9), later = new Date(2026, 11, 11, 22);
  const schedule = helper.sm2Review(undefined, true, now);
  assert.equal(helper.isReviewDue(undefined, now), true);
  assert.equal(helper.isReviewDue({ ...schedule, nextReviewAt: later.toISOString() }, now), true);
  assert.equal(helper.isReviewDue(schedule, now), false);
  assert.equal(helper.saveReviewSchedule('alice', 'doc', { card: schedule }), true);
  assert.equal(helper.listReviewSchedule('alice', 'doc').card.interval, 1);
  assert.equal(Object.keys(helper.listReviewSchedule('bob', 'doc')).length, 0);
  assert.equal(Object.keys(helper.listReviewSchedule('alice', 'other')).length, 0);
  values.set(helper.reviewScheduleKey('alice', 'doc'), JSON.stringify({ broken: { ...schedule, interval: -1 }, bad: { ...schedule, nextReviewAt: 'NaN' } }));
  assert.equal(Object.keys(helper.listReviewSchedule('alice', 'doc')).length, 0);
  storage.setItem = () => { throw new Error('blocked'); };
  assert.equal(helper.saveReviewSchedule('alice', 'doc', { card: schedule }), false);
  assert.ok(events.includes('edumind:study-local-changed'));
});

test('presentation BKT bands honor exact .5/.8 boundaries without modifying the server category mapping', () => {
  const helper = load('mindmap-display', {}, { '@/lib/text': load('text') });
  assert.equal(helper.masteryDisplayBand(.4999), 'weak'); assert.equal(helper.masteryDisplayBand(.5), 'medium');
  assert.equal(helper.masteryDisplayBand(.7999), 'medium'); assert.equal(helper.masteryDisplayBand(.8), 'strong');
  const record = { concept_id: 'c', mastery: .81, mastery_category: 'weak' };
  assert.equal(helper.mapConceptMastery([{ node_id: 'n', concept_id: 'c' }], [record]).get('n').category, 'weak');
  assert.equal(record.mastery_category, 'weak');
});

test('display preferences accept only booleans and recover from invalid browser storage', () => {
  const { parsePreferences } = load('study-preferences');
  assert.equal(parsePreferences('{"dyslexia":true,"contrast":"true","lowBandwidth":1}').dyslexia, true);
  assert.equal(parsePreferences('{"contrast":"true"}').contrast, false);
  assert.equal(parsePreferences('null').lowBandwidth, false);
  assert.equal(parsePreferences('{broken').contrast, false);
});

test('exact source offsets resolve repeated quotes and convert Python characters after emoji to UTF-16', () => {
  const { readerQuoteRange, quoteRange } = load('reader-navigation');
  const source = '😀 Nguồn lặp. Nguồn lặp.';
  assert.equal(quoteRange(source, 'Nguồn lặp.'), null);
  const rawStart = Array.from('😀 Nguồn lặp. ').length;
  const range = readerQuoteRange(source, { page: 1, quote: 'Nguồn lặp.', rawStart, rawEnd: rawStart + 10 });
  assert.ok(range); assert.equal(source.slice(range.start, range.end), 'Nguồn lặp.');
  assert.equal(range.start, '😀 Nguồn lặp. '.length);
  assert.equal(readerQuoteRange(source, { page: 1, quote: 'Nguồn lặp.', rawStart: 0, rawEnd: 10 }), null);
  assert.equal(readerQuoteRange(source, { page: 1, quote: 'Nguồn lặp.', rawStart: 5 }), null);
});

test('new retrieval styles and community mutations use transport deadlines and propagate AbortSignal', async () => {
  const calls = [];
  const { api } = load('api', { Headers, FormData, process: { env: {} },
    document: { documentElement: { dataset: { lowBandwidth: 'true' } } },
    fetch: async (url, options) => { calls.push({ url, options }); return new Response(JSON.stringify({ context: { passages: [] } })); },
  }, { '@/lib/ai-errors': load('ai-errors'), '@/lib/api-transport': load('api-transport') });
  const controller = new AbortController();
  await api.answerQuestion('@browser-session', 'doc', 'Một câu hỏi', controller.signal, 'socratic');
  const body = JSON.parse(calls[1].options.body);
  assert.equal(body.response_style, 'socratic'); assert.equal(body.allow_external_processing, true);
  assert.equal(body.top_k, 3); assert.equal(body.token_budget, 768);
  await api.communityVote('@browser-session', 'set/one', true, controller.signal);
  await api.communityWithdraw('@browser-session', 'set/one', controller.signal);
  assert.equal(calls[2].options.method, 'PUT'); assert.equal(calls[3].options.method, 'DELETE');
  assert.ok(calls[3].url.endsWith('/community/set%2Fone'));
  assert.ok(calls.every(call => call.options.signal instanceof AbortSignal));
});

test('selection toolbar exposes four actions, cancels gestures, and no hint component reads the key', () => {
  const reader = source('components/document-reader.tsx'), deck = source('components/document-flashcard-deck.tsx');
  for (const label of ['Giải thích dễ hiểu', 'Cho ví dụ thực tế', 'Hỏi gợi mở (Socratic)', 'Tạo thẻ ghi nhớ']) assert.ok(reader.includes(label));
  const swipe = source('components/swipe-card.tsx');
  assert.match(swipe, /onPointerCancel/); assert.match(swipe, /drag="x"/); assert.match(swipe, /onRecall\(info.offset.x > 0\)/);
  assert.match(deck, /<SwipeCard key=\{activeCard.id\}/); assert.match(deck, /key=\{`review:/);
  assert.doesNotMatch(source('components/socratic-hints.tsx'), /correct_option_id|explanation|api\./);
  assert.match(source('components/site-shell.tsx'), /startViewTransition/);
  assert.match(source('components/celebration.tsx'), /fire.reset\(\)/);
});
