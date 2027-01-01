// Run: node --import ./tests/unit/register-ts.mjs --test tests/unit/codeMapModel.test.mjs
import assert from "node:assert/strict";
import { test } from "node:test";

import { affectedByRepository, buildImpactMap, chainSteps, firstAffected, nextMapNode, originInScope, pathLevel, selectionLimit,
  shortRevision, testsOfNode } from "../../src/chat/coding/map/codeMapModel.ts";
import { relationWord, statusWords, typeWord, warningWord } from "../../src/chat/coding/map/codeMapWords.ts";
import { REV_A, chain, crossRepositoryImpact, impact, node, repository, summary } from "./codeMapSupport.mjs";

test("a path is verified only when the service says static; an unknown step makes it unknown", () => {
  const target = node("x", "one");
  const level = (relations, confidence, evidence) =>
    pathLevel(chain(target, ["api", ...relations.map((_, index) => `n${index}`)], relations, confidence, evidence));
  assert.equal(level(["calls"], ["EXTRACTED"], "static"), "verified");
  assert.equal(level(["calls"], ["INFERRED"], "candidate"), "partial");
  assert.equal(level(["consumes"], ["declared"], "candidate"), "partial", "a declared contract is never upgraded");
  assert.equal(level(["calls", "calls"], ["EXTRACTED", "unknown"], "candidate"), "unknown");
  assert.equal(level(["calls"], ["SOMETHING_NEW"], "candidate"), "unknown");
  assert.equal(level(["defines"], ["EXTRACTED"], "structure"), "structure");
  assert.equal(level(["calls"], ["EXTRACTED"], "something_new"), "unknown");
});

test("columns follow the distance and arrow keys follow the chain", () => {
  const map = buildImpactMap(crossRepositoryImpact("w"));
  assert.deepEqual(map.lanes.map((lane) => [lane.distance, lane.paths.map((path) => path.node_id)]), [[1, ["client", "handler"]], [2, ["page"]]]);
  assert.deepEqual(map.seeds.map((seed) => seed.id), ["api"]);
  assert.equal(firstAffected(map), "client");
  assert.equal(nextMapNode(map, "client", "ArrowDown"), "handler");
  assert.equal(nextMapNode(map, "handler", "ArrowUp"), "client");
  assert.equal(nextMapNode(map, "client", "ArrowRight"), "page");
  assert.equal(nextMapNode(map, "page", "ArrowLeft"), "client");
  assert.equal(nextMapNode(map, "client", "ArrowLeft"), null, "the start is no choice");
  assert.equal(nextMapNode(map, "handler", "ArrowRight"), null);
  assert.equal(nextMapNode(map, "client", "End"), "handler");
  assert.equal(nextMapNode(map, "client", "a"), null);
});

test("each step names its evidence; a contract keeps its own file", () => {
  const data = crossRepositoryImpact("w");
  const map = buildImpactMap(data);
  const steps = chainSteps(map, data.edges, map.paths.page);
  assert.deepEqual(steps.map((step) => [step.dependent.id, step.relation, step.target.id, step.evidencePath, step.evidenceLine, step.level, step.contract]), [
    ["client", "consumes", "api", "src/http.py", 7, "partial", true],
    ["page", "calls", "client", "src/page.py", 8, "unknown", false],
  ]);
});

test("containment alone is not the first affected item, and an empty result has none", () => {
  const file = node("file", "one", REV_A, { node_type: "file" });
  const far = node("far", "one");
  const map = buildImpactMap(impact("w", { nodes: [file, far], paths: [
    chain(file, ["api", "file"], ["defines"], ["EXTRACTED"], "structure"),
    chain(far, ["api", "file", "far"], ["defines", "imports"], ["EXTRACTED", "EXTRACTED"], "candidate")] }));
  assert.equal(firstAffected(map), "far");
  assert.equal(firstAffected(buildImpactMap(impact("w"))), null);
});

test("files are grouped with the changed repository first; tests belong to the item they check", () => {
  const data = crossRepositoryImpact("w");
  assert.deepEqual(affectedByRepository(data).map((group) => [group.id, group.files.map((file) => file.path)]),
    [["one", ["src/handler.py"]], ["two", ["src/client.py", "src/page.py"]]]);
  assert.equal(testsOfNode(data.test_candidates, "handler").length, 1);
  assert.equal(testsOfNode(data.test_candidates, "client").length, 0);
});

test("the start repository stays inside the scope and must be indexed", () => {
  const rows = [repository("empty", { run_id: null, revision: null, state: "not_indexed" }), repository("one"), repository("two")];
  const all = rows.map((row) => row.id);
  assert.equal(originInScope(rows, all, ""), "one");
  assert.equal(originInScope(rows, all, "two"), "two");
  assert.equal(originInScope(rows, ["empty", "two"], "one"), "two");
  assert.equal(originInScope(rows, ["empty"], "one"), "");
  assert.deepEqual([selectionLimit(summary("w", rows)), selectionLimit(summary("w", rows, { max_selection: 10 }))], [25, 10]);
});

test("SQL views and indexes are named in both languages", () => {
  assert.deepEqual(["view", "index"].map((type) => typeWord("en", type)), ["View", "Index"]);
  assert.deepEqual(["view", "index"].map((type) => typeWord("de", type)), ["Sicht", "Index"]);
});

test("only commit hashes are shortened, and unknown codes stay visible in both languages", () => {
  assert.equal(shortRevision("run:01234567-89ab-4def-8012-3456789abcde"), "run:01234567…");
  assert.equal(shortRevision(REV_A), "a".repeat(12));
  assert.equal(shortRevision("run:1234567890abcdef"), "run:1234567890abcdef");
  assert.equal(warningWord("de", "brand_new"), "brand_new");
  assert.match(relationWord("en", "helm_values"), /helm_values/);
  assert.match(relationWord("de", "helm_values"), /hängt ab von.*helm_values/);
  assert.equal(statusWords("en", "brand_new").label, "brand_new");
  assert.match(statusWords("de", "brand_new").hint, /unbekannt/);
});
