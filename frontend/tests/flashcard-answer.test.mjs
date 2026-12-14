import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {createRequire} from 'node:module';
import vm from 'node:vm';
const require=createRequire(import.meta.url),module={exports:{}};
vm.runInNewContext(require('typescript').transpileModule(readFileSync(new URL('../lib/text.ts',import.meta.url),'utf8'),{compilerOptions:{module:1,target:9}}).outputText,{module,exports:module.exports});
const {hasDistinctFlashcardAnswer}=module.exports;

test('flashcards cannot show the question or a bare question subject as the answer',()=>{
 for(const [front,back] of [
  ['Em hãy đặt một bài toán với 7 × 4.','Em hãy đặt một bài toán với 7 × 4.'],
  ['PHÉP NHÂN?','Phép nhân!'],
  ['Bảng nhân từ 6 đến 10 là gì?','Bảng nhân từ 6 đến 10'],
  ['Thuật ngữ này nghĩa là gì?','Thuật ngữ này'],
  ['Câu hỏi\n hai dòng?','Câu hỏi hai dòng'],['','Có đáp án'],
 ])assert.equal(hasDistinctFlashcardAnswer(front,back),false,front);
 assert.equal(hasDistinctFlashcardAnswer('Phép nhân?'.normalize('NFD'),'Phép nhân'),false);
});
test('distinct source-backed answers retain numerical and mathematical content',()=>{
 assert.equal(hasDistinctFlashcardAnswer('2 × 3 bằng bao nhiêu?','2 × 3 = 6'),true);
 assert.equal(hasDistinctFlashcardAnswer('Một hộp có 6 bút. Bốn hộp có bao nhiêu?','24 chiếc bút chì.'),true);
 assert.equal(hasDistinctFlashcardAnswer('1 + 2','1 - 2'),true);
 assert.equal(hasDistinctFlashcardAnswer('3.5','35'),true);
 assert.equal(hasDistinctFlashcardAnswer('1,5','15'),true);
});
