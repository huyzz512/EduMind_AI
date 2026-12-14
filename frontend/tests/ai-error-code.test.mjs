import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {createRequire} from 'node:module';
import vm from 'node:vm';
const require=createRequire(import.meta.url),module={exports:{}};
vm.runInNewContext(require('typescript').transpileModule(readFileSync(new URL('../lib/ai-errors.ts',import.meta.url),'utf8'),{compilerOptions:{module:1,target:9}}).outputText,{module,exports:module.exports});
const {aiServiceErrorCode,aiServiceErrorMessage}=module.exports;
test('batch decisions retain stable source error codes independently of localized messages',()=>{
 assert.equal(aiServiceErrorCode('AI processing failed: mcq_no_answerable_objective'),'mcq_no_answerable_objective');
 assert.equal(aiServiceErrorCode({code:'mcq_no_answerable_objective'}),'mcq_no_answerable_objective');
 assert.ok(aiServiceErrorMessage('AI processing failed: mcq_no_answerable_objective').includes('chưa đủ dữ kiện'));
 assert.equal(aiServiceErrorCode({code:'private upstream text with spaces'}),null);
 assert.equal(aiServiceErrorCode([{msg:'Invalid request data'}]),null);
});
