import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import vm from 'node:vm';
const require = createRequire(import.meta.url);
const ts = require('typescript');
const source = readFileSync(new URL('../lib/reader-navigation.ts', import.meta.url), 'utf8');
const context = {module: {exports: {}}, URLSearchParams};
context.exports = context.module.exports;
vm.runInNewContext(ts.transpileModule(source, {compilerOptions: {module: ts.ModuleKind.CommonJS}}).outputText, context);
const { readerPageFromSearch } = context.module.exports;

test('source page links select the requested page and clamp to the authorized PDF length', () => {
  assert.equal(readerPageFromSearch('?page=8', 20), 8);
  assert.equal(readerPageFromSearch('?page=999', 20), 20);
  assert.equal(readerPageFromSearch('', 20), null);
});

test('source page links reject invalid page parameters', () => {
  for (const query of ['?page=-1', '?page=0', '?page=NaN', '?page=1.5', '?page=https://other.test', '?page=Infinity']) {
    assert.equal(readerPageFromSearch(query, 20), null);
  }
});
