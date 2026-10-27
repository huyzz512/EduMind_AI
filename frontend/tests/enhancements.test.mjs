import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync, existsSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { resolve, dirname } from "node:path";
const root = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const src = file => readFileSync(resolve(root, file), "utf8");

test("Data-Centric quality page only reads real source data and does not approve artifacts", () => {
  const panel = src("components/document-quality.tsx");
  const detail = src("components/document-detail.tsx");
  assert.match(detail, /section === "quality"/);
  assert.match(src("app/documents/[id]/[section]/page.tsx"), /"quality"/);
  assert.match(panel, /status === "accepted"/);
  assert.match(panel, /needsOcr/);
  assert.match(panel, /chưa có báo cáo chính thức từ Backend/);
  assert.doesNotMatch(panel, /updateLearning|approveArtifact/);
});

test("Quiz does not select using fixed seed and can restore server session", () => {
  const api = src("lib/api.ts");
  const quiz = src("components/document-quiz.tsx");
  assert.doesNotMatch(api, /seed:\s*42/);
  assert.match(quiz, /api\.getQuiz\(token, unfinished\.id\)/);
  assert.match(quiz, /api\.getQuizResult\(token, row\.id\)/);
  assert.match(quiz, /documentMastery = mastery\.filter/);
  assert.match(quiz, /Hôm nay nên ôn gì/);
  assert.doesNotMatch(quiz, /getQuizResult\(token, unfinished\.id\)/);
});

test("Admin route requires role and uses backend admin overview", () => {
  assert.ok(existsSync(resolve(root,"app/admin/page.tsx")));
  assert.match(src("app/admin/page.tsx"), /user\?\.role !== "admin"/);
  assert.match(src("lib/api.ts"), /\/admin\/overview/);
});

test("App has route fallback components", () => {
  for (const path of ["app/loading.tsx", "app/error.tsx", "app/not-found.tsx"]) assert.ok(existsSync(resolve(root,path)));
});

test("Flashcard self-assessment stays device-local and does not overwrite BKT", () => {
  const file = src("components/document-learning.tsx");
  assert.match(file, /Chưa nhớ · Ôn lại/);
  assert.match(file, /Đã nhớ/);
  assert.match(file, /localStorage\.setItem/);
  assert.match(file, /chưa đồng bộ BKT/);
});
