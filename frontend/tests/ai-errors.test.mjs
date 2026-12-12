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

test('Quiz authentication error identifies OpenAI rather than embedding and keeps trace ID once', () => {
  const message = learningErrorMessage({status: 503, message: 'AI processing failed: provider_authentication',
    requestId: 'trace-123'});
  assert.match(message, /OpenAI từ chối xác thực/);
  assert.doesNotMatch(message, /embedding/);
  assert.equal(message.split('trace-123').length - 1, 1);
});

test('translated ApiError survives the learning helper without becoming a generic 503', () => {
  const translated = messages.aiServiceErrorMessage('AI processing failed: provider_rate_limited');
  const message = learningErrorMessage({status: 503,
    message: `${translated} (Mã yêu cầu: trace-456)`, requestId: 'trace-456'});
  assert.match(message, /giới hạn tốc độ/);
  assert.doesNotMatch(message, /hết credit/);
  assert.equal(message.split('trace-456').length - 1, 1);
});

test('quota is distinct from rate limiting and worker errors never display upstream bodies', () => {
  assert.match(messages.aiServiceErrorMessage('provider_insufficient_quota'), /hết credit/);
  assert.match(messages.aiServiceErrorMessage({code:'provider_timeout', message:'secret upstream body'}), /phản hồi quá chậm/);
  const unknown = messages.aiServiceErrorMessage({code:'new_worker_code', safe_detail:'private-provider-output'});
  assert.match(unknown, /Không thể hoàn tất/);
  assert.doesNotMatch(unknown, /new_worker_code|private-provider-output/);
  assert.match(messages.aiServiceErrorMessage('encrypted_pdf'), /mật khẩu/);
  assert.match(messages.aiServiceErrorMessage('knowledge_preparation_required'), /trích xuất tri thức/);
  assert.match(messages.aiServiceErrorMessage('storage_temporarily_unavailable'), /Kho dữ liệu/);
});

test('model access, embedding and database failures have distinct messages', () => {
  assert.match(messages.aiServiceErrorMessage('AI processing failed: provider_model_not_found'), /Model OpenAI/);
  assert.match(messages.aiServiceErrorMessage('BGE-M3 model is not available or misconfigured'), /embedding BGE-M3/);
  assert.match(messages.aiServiceErrorMessage('Unable to persist learning artifact'), /cơ sở dữ liệu/);
  assert.equal(messages.aiServiceErrorMessage('arbitrary upstream text'), null);
});


test('real preparation and mindmap prerequisites have actionable Vietnamese messages', () => {
  assert.match(messages.aiServiceErrorMessage({code:'invalid_preparation_output', message:'private provider output'}), /model snapshot/);
  assert.match(messages.aiServiceErrorMessage('preparation_model_revision_mismatch'), /chuẩn bị lại tri thức/);
  assert.match(messages.aiServiceErrorMessage('no_explicit_relations'), /chưa có quan hệ/);
  assert.match(messages.aiServiceErrorMessage('duplicate_claim_id'), /tham chiếu nội dung bị trùng/);
  assert.doesNotMatch(messages.aiServiceErrorMessage({code:'invalid_preparation_output', message:'private provider output'}), /private provider/);
});
