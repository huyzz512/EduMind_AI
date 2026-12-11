/** Read-only contract probes; run with node --test scripts/review_handover_07_ui.mjs.
 * Requires the existing frontend dev dependencies. Does not start/edit the app.
 */
import test from "node:test";
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {createRequire} from "node:module";
import vm from "node:vm";

const frontend = new URL("../../frontend/", import.meta.url);
const ts = createRequire(new URL("package.json", frontend))("typescript");
const cache = new Map();
function load(name) {
  if (cache.has(name)) return cache.get(name);
  const module = {exports: {}};
  const code = ts.transpileModule(readFileSync(new URL(`lib/${name}.ts`, frontend), "utf8"), {
    compilerOptions: {module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022},
  }).outputText;
  vm.runInNewContext(code, {module, exports: module.exports, URLSearchParams,
    require: id => {
      assert.equal(id, "@/lib/text");
      return load("text");
    }});
  cache.set(name, module.exports);
  return module.exports;
}

test("reader converts Python Unicode offsets to UTF-16 and refuses ambiguous quotes", () => {
  const {readerQuoteRange, quoteRange} = load("reader-navigation");
  const source = "🧪 Tế bào";
  const range = readerQuoteRange(source, {page: 1, quote: "Tế bào", rawStart: 2, rawEnd: 8});
  assert.equal(range.start, 3);
  assert.equal(source.slice(range.start, range.end), "Tế bào");
  assert.equal(quoteRange("Cell. Cell.", "Cell."), null);
});

test("mastery uses distinct concept IDs even when labels are identical", () => {
  const nodes = [{node_id: "n1", concept_id: "java-language", label: "Java"},
    {node_id: "n2", concept_id: "java-island", label: "Java"}];
  const result = load("mindmap-display").mapConceptMastery(nodes, [
    {concept_id: "java-language", mastery: .9, mastery_category: "strong"},
    {concept_id: "java-island", mastery: .2, mastery_category: "weak"},
  ]);
  assert.equal(result.get("n1").value, .9);
  assert.equal(result.get("n2").value, .2);
});

test("KNOWN GAP: display filtering hides one same-label node despite distinct concept IDs", () => {
  const nodes = [{node_id: "n1", concept_id: "java-language", label: "Java", evidence_ids: ["e1"]},
    {node_id: "n2", concept_id: "java-island", label: "Java", evidence_ids: ["e2"]}];
  const result = load("mindmap-display").prepareMindmap({kind: "mindmap", nodes, edges: []});
  assert.equal(result.nodes.length, 1);
  assert.equal(result.omitted, 1);
  // Characterization for Dai's handoff, not the desired behavior or an AI fix.
});
