import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
const root=resolve(dirname(fileURLToPath(import.meta.url)), '..');
const source= f=>readFileSync(resolve(root,f),'utf8');

test('browser sessions restore on page refresh without localStorage JWT',()=>{
 const auth=source('components/auth-provider.tsx');const api=source('lib/api.ts');
 assert.match(auth,/api\.me\(SESSION_AUTH_MARKER\)/);
 assert.match(auth,/api\.sessionLogin\(/);
 assert.match(auth,/api\.sessionLogout\(/);
 assert.match(api,/credentials: "include"/);
 assert.doesNotMatch(auth,/localStorage\.setItem/);
});

test('home includes processed documents and shows processing docs rather than hiding them',()=>{
 const home=source('app/page.tsx');
 assert.match(home,/doc\.status === "processed"/);
 assert.match(home,/docs\.slice\(0,4\)/);
 assert.match(home,/initializing/);
 const library=source('app/documents/page.tsx');
 assert.match(library,/"processed", "completed"/);
});

test('reader requires explicit consent for paid live QA',()=>{
 const reader=source('components/document-reader.tsx');const api=source('lib/api.ts');
 assert.match(reader,/useRealAi/);
 assert.match(reader,/api\.answerQuestion/);
 assert.match(api,/allow_external_processing: true/);
 assert.match(api,/\/retrieval\/answer/);
});
