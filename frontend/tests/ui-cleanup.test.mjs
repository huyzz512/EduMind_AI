import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, resolve } from "node:path";
const root = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const source = (name) => readFileSync(resolve(root, name), "utf8");

test("summary uses structured PDF line rendering rather than pre-wrap", () => {
  const ui = source("components/document-learning.tsx");
  assert.ok(ui.includes("summaryBlocks(data.summary_text)"));
  assert.ok(!ui.includes("whitespace-pre-wrap text-sm leading-8"));
});
test("mindmap filters meaningless labels and only renders evidenced relations", () => {
  const helper = source("lib/mindmap-display.ts");
  assert.ok(helper.includes("prepareMindmap"));
  assert.ok(helper.includes("edge.evidence_ids?.length > 0"));
  assert.ok(source("components/learning-mindmap.tsx").includes("hasConnections"));
});
test("UI translates quiz statuses, warnings and hides concept ids", () => {
  const quiz = source("components/document-quiz.tsx");
  assert.ok(quiz.includes("reasonsForUser(recommendation.fallback_reasons)"));
  assert.ok(quiz.includes("quizStatusLabel(h.status)"));
  assert.ok(quiz.includes("readableConceptLabel(a.concept_id"));
  assert.ok(quiz.includes("readableConceptLabel(m.concept_id"));
  assert.ok(!quiz.includes("{h.status}"));
  assert.ok(!quiz.includes("{a.concept_id}"));
  assert.ok(!quiz.includes("{m.concept_id}:"));
});
test("Dashboard conceals opaque concept ID and still uses real stats", () => {
  const dashboard = source("app/dashboard/page.tsx");
  assert.ok(dashboard.includes("readableConceptLabel(c.concept_id"));
  assert.ok(dashboard.includes("api.studentDashboard"));
});
test("Unapproved learning content remains hidden and fixture mode is disclosed", () => {
  const ui = source("components/document-learning.tsx");
  assert.ok(ui.includes('item.status !== "accepted"'));
  assert.ok(ui.includes('item.mode === "fixture_test"'));
});
test("Dark styles use semantic theme tokens without fragile class selector overrides", () => {
  const css = source("app/globals.css");
  assert.ok(css.includes('html.dark {'));
  assert.ok(css.includes('--primary-soft:'));
  assert.ok(css.includes('.edm-learning-card { background: rgb(var(--surface))'));
  assert.ok(!css.includes('html.dark .bg-white:not('));
});
