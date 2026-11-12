import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import vm from 'node:vm';

const require = createRequire(import.meta.url);
const ts = require('typescript');
function load(name, dependencies = {}) {
  const source = readFileSync(new URL(`../lib/${name}.ts`, import.meta.url), 'utf8');
  const js = ts.transpileModule(source, {compilerOptions: {
    module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022,
  }}).outputText;
  const context = { module: {exports: {}}, require: id => {
    assert.ok(id in dependencies, `Unexpected import ${id}`);
    return dependencies[id];
  }};
  context.exports = context.module.exports;
  vm.runInNewContext(js, context);
  return context.module.exports;
}
const messages = load('ai-errors');
const { learningErrorMessage } = load('topic-suggestions', {'@/lib/ai-errors': messages});

test('Quiz authentication error identifies Gemini rather than embedding and keeps trace ID once', () => {
  const message = learningErrorMessage({status: 503, message: 'AI processing failed: provider_authentication',
    requestId: 'trace-123'});
  assert.match(message, /Gemini từ chối xác thực/);
  assert.doesNotMatch(message, /embedding/);
  assert.equal(message.split('trace-123').length - 1, 1);
});

test('translated ApiError survives the learning helper without becoming a generic 503', () => {
  const translated = messages.aiServiceErrorMessage('AI processing failed: provider_rate_limited');
  const message = learningErrorMessage({status: 503,
    message: `${translated} (Mã yêu cầu: trace-456)`, requestId: 'trace-456'});
  assert.match(message, /quota/);
  assert.equal(message.split('trace-456').length - 1, 1);
});

test('model access, embedding and database failures have distinct messages', () => {
  assert.match(messages.aiServiceErrorMessage('AI processing failed: provider_model_not_found'), /Model Gemini/);
  assert.match(messages.aiServiceErrorMessage('BGE-M3 model is not available or misconfigured'), /embedding BGE-M3/);
  assert.match(messages.aiServiceErrorMessage('Unable to persist learning artifact'), /cơ sở dữ liệu/);
  assert.equal(messages.aiServiceErrorMessage('arbitrary upstream text'), null);
});
