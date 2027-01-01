// Run: node --import ./tests/unit/register-ts.mjs --test tests/unit/systemMapImpact.test.mjs
import assert from "node:assert/strict";
import fs from "node:fs";
import { createRequire } from "node:module";
import path from "node:path";
import { test } from "node:test";
import { fileURLToPath } from "node:url";
import vm from "node:vm";
import { createElement } from "react";
import TestRenderer from "react-test-renderer";

import { visibleChanges } from "../../src/chat/coding/changes/reviewScope.ts";
import { buildImpactView, cardMarks } from "../../src/chat/coding/map/systemMapImpact.ts";
import { buildSystem, fileKey, homeOf } from "../../src/chat/coding/map/systemMapModel.ts";
import { buildScene, PAGE_SIZE, REST } from "../../src/chat/coding/map/systemMapScene.ts";
import { REV_A, REV_B, act, byTestId, click, impact, words } from "./codeMapSupport.mjs";

const REV_C = "c".repeat(40);
const file = (id, repository, filePath, revision = REV_A) => ({ id, repository, revision, path: filePath });
const at = (repository, filePath, revision = REV_A) => ({ repository, revision, path: filePath });
const candidate = (nodeId, repository, filePath, revision = REV_A) =>
  ({ node_id: nodeId, line: 1, reason: "test_path", ...at(repository, filePath, revision) });
const graphOf = (files) => ({ workspace_id: "w", status: "ready", limits_reached: [], links: [], files,
  repositories: [["one", REV_A], ["two", REV_B]].map(([id, revision]) => ({ id, name: `${id}-name`, revision, state: "ready" })) });
const system = () => graphOf([
  file("api", "one", "src/api.ts"), file("handler", "one", "src/handler.ts"), file("check", "one", "tests/check.ts"),
  file("client", "two", "app/client.ts", REV_B), file("page", "two", "app/page.ts", REV_B), file("spec", "two", "spec/page.ts", REV_B),
]);
const changes = (files, extra = {}) =>
  visibleChanges({ checkouts: [{ repository_id: "one", base: REV_C, head: REV_A, state: "available", files, ...extra }] });
const inspected = (extra = {}) => impact("w", {
  affected_files: [at("one", "src/handler.ts"), at("two", "app/client.ts", REV_B), at("two", "app/page.ts", REV_B)],
  test_candidates: [candidate("t1", "two", "spec/page.ts", REV_B), candidate("t2", "two", "spec/page.ts", REV_B), candidate("t3", "one", "tests/check.ts")],
  ...extra,
});
const modified = { old_path: "src/api.ts", new_path: "src/api.ts" };
const viewOf = (overlay, graph = system()) => {
  const model = buildSystem(graph);
  return { model, view: buildImpactView(model, graph.workspace_id, overlay) };
};
const ids = (located) => located.places.map((place) => place.file.id).sort();

test("files, folders and repositories carry the number of distinct files of each kind", () => {
  const { model, view } = viewOf({ changed: changes([modified]), impact: inspected() });
  assert.deepEqual([ids(view.found.changed), ids(view.found.affected), ids(view.found.test)],
    [["api"], ["client", "handler", "page"], ["check", "spec"]]);
  const of = (repository) => view.marks.get(model.root.children.find((place) => place.repository === repository).id);
  assert.deepEqual(of("one"), { changed: 1, affected: 1, test: 1 });
  assert.deepEqual(of("two"), { changed: 0, affected: 2, test: 1 });
  assert.deepEqual(view.marks.get(model.places.get(fileKey("client")).parent.id), { changed: 0, affected: 2, test: 0 });
  assert.deepEqual(view.marks.get("root"), { changed: 1, affected: 3, test: 2 });
  assert.equal(view.found.changed.otherRevision + view.found.changed.missing, 0, "the other side of a modified file is no gap");
});

test("only the exact repository, revision and path match, and the rest is counted", () => {
  const renamed = { old_path: "src/old.ts", new_path: "src/api.ts" };
  const { view } = viewOf({ changed: changes([renamed, { new_path: "README.md" }]) });
  assert.deepEqual([ids(view.found.changed), view.found.changed.otherRevision, view.found.changed.missing], [["api"], 1, 1]);
  const old = viewOf({ changed: changes([modified], { head: REV_B }) }).view.found.changed;
  assert.deepEqual([ids(old), old.otherRevision, old.missing], [[], 1, 0]);
  const foreign = viewOf({ impact: inspected({ test_candidates: [], affected_files: [
    at("two", "src/api.ts", REV_B), at("two", "app/client.ts"), at("gone", "src/api.ts")] }) }).view.found.affected;
  assert.deepEqual([ids(foreign), foreign.otherRevision, foreign.missing], [[], 1, 2]);
});

test("a stale, pending, failed or absent inspection is unknown and leaves the diff in place", () => {
  const cases = [
    [{ impact: { ...inspected(), workspace_id: "other" } }, "stale"],
    [{ impact: inspected({ revision: REV_C }) }, "stale"],
    [{ impact: inspected(), pending: true }, "pending"],
    [{ impact: inspected(), unavailable: true }, "unavailable"],
    [{ impact: inspected({ status: "revision_mismatch" }) }, "failed"],
    [{}, "none"],
  ];
  for (const [overlay, state] of cases) {
    const { view } = viewOf({ changed: changes([modified]), ...overlay });
    assert.equal(view.inspection.state, state);
    assert.deepEqual([view.found.affected, view.found.test], [undefined, undefined], state);
    assert.deepEqual(ids(view.found.changed), ["api"]);
  }
  assert.equal(viewOf(undefined).view, null);
  assert.equal(viewOf({}).view, null);
});

test("known gaps turn a ready inspection into a partial one", () => {
  assert.equal(viewOf({ impact: inspected() }).view.inspection.status, "ready");
  for (const gap of [{ truncated: true }, { limits_reached: ["test_limit"] }, { warning_count: 1 }, { contract_warnings: [{ code: "ambiguous", message: "" }] }]) {
    assert.equal(viewOf({ impact: inspected(gap) }).view.inspection.status, "partial");
  }
  assert.equal(viewOf({ impact: inspected({ status: "truncated" }) }).view.inspection.status, "truncated");
});

const manyFiles = () => {
  const graph = graphOf(Array.from({ length: PAGE_SIZE + 5 }, (_, index) => file(`f${index}`, "one", `src/f${String(index).padStart(3, "0")}.ts`)));
  graph.repositories.pop();
  return graph;
};
const manyAffected = () => inspected({ test_candidates: [], affected_files: manyFiles().files.map((item) => at("one", item.path)) });

test("the card for other pages carries the marks that are not visible", () => {
  const { model, view } = viewOf({ impact: manyAffected() }, manyFiles());
  const scene = buildScene(model, homeOf(model), 0);
  assert.equal(cardMarks(view, scene, scene.cards.find((card) => card.id === REST)).affected, 5);
  assert.equal(cardMarks(null, scene, scene.cards[0]), undefined);
});

function loadMap() {
  const require = createRequire(import.meta.url);
  const ts = require("typescript");
  const cache = new Map();
  const load = (name) => {
    if (cache.has(name)) return cache.get(name).exports;
    const module = { exports: {} };
    cache.set(name, module);
    const code = ts.transpileModule(fs.readFileSync(name, "utf8"), { compilerOptions: {
      module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022, jsx: ts.JsxEmit.ReactJSX, esModuleInterop: true } }).outputText;
    vm.runInThisContext(`(function (module, exports, require) {${code}\n})`, { filename: name })(module, module.exports, (wanted) => {
      if (wanted.endsWith(".css")) return {};
      if (wanted === "./ArchitectureViewport") return { ArchitectureViewport: (props) => createElement("div", null, props.children) };
      if (!wanted.startsWith(".")) return require(wanted);
      const base = path.resolve(path.dirname(name), wanted);
      return load([".tsx", ".ts"].map((extension) => base + extension).find((item) => fs.existsSync(item)));
    });
    return module.exports;
  };
  const source = (name) => load(fileURLToPath(new URL(`../../src/${name}`, import.meta.url)));
  return { SystemMap: source("chat/coding/map/SystemMap.tsx").SystemMap, i18n: source("i18n/index.ts") };
}

async function mount(overlay, graph = system()) {
  const { SystemMap, i18n } = loadMap();
  const element = (value) => createElement(SystemMap, { graph, overlay: value, onInspect() {} });
  let view;
  await act(async () => { view = TestRenderer.create(element(overlay)); });
  return { view, i18n, update: (value) => act(async () => { view.update(element(value)); }), close: () => act(async () => { view.unmount(); }) };
}
const all = (view) => words(view.root);
const chip = (view, label) => view.root.findAll((item) => item.type === "button" && words(item).includes(label) && "aria-pressed" in item.props
  && item.props.className.includes("system-map__chip"))[0];
const card = (view, name) => byTestId(view, "system-card").find((item) => words(item.findByType("strong")) === name);
const rowNamed = (view, name) => view.root.findAll((item) => item.type === "button" && item.props.className === "system-map__row"
  && words(item).startsWith(name))[0];

test("the filter lists the files of one kind and jumps into another repository", async () => {
  const { view, close } = await mount({ changed: changes([modified]), impact: inspected(), label: "src/api.ts" });
  assert.match(all(view), /Impact and tests for.*one-name.*src\/api\.ts/);
  assert.match(words(card(view, "two-name")), /2 files may be affected.*1 file with test candidates/);
  await click(chip(view, "May be affected"));
  assert.equal(chip(view, "May be affected").props["aria-pressed"], true);
  assert.match(card(view, "two-name").props.className, /is-hit/);
  await click(rowNamed(view, "client.ts"));
  assert.equal(words(view.root.findByType("h3")), "client.ts");
  assert.match(words(card(view, "client.ts")), /! May be affected/);
  await click(chip(view, "Test candidates"));
  assert.match(all(view), /not measured test coverage/);
  await click(rowNamed(view, "page.ts"));
  assert.equal(words(view.root.findByType("h2")), "spec");
  await close();
});

test("a long list stays bounded and reaches a file on a later map page", async () => {
  const { view, close } = await mount({ impact: manyAffected() }, manyFiles());
  assert.doesNotMatch(all(view), /whole diff/, "without a diff there is none to compare with");
  await click(chip(view, "May be affected"));
  const list = () => view.root.findByProps({ "aria-label": "May be affected", className: "system-map__list" });
  assert.equal(list().findAllByType("li").length, 6);
  const pager = view.root.findAll((item) => item.type === "div" && item.props["aria-label"] === "May be affected")[0];
  const next = () => pager.findAllByType("button")[1];
  for (let step = 0; step < 3; step += 1) await click(next());
  await click(list().findAllByType("button").at(-1));
  assert.ok(card(view, "f020.ts"));
  await close();
});

test("a pending or stale inspection says so without numbers, and the map is unchanged without an overlay", async () => {
  const { view, update, close } = await mount({ changed: changes([modified]), pending: true });
  assert.match(all(view), /Reading the impact/);
  assert.equal(chip(view, "May be affected"), undefined);
  assert.ok(chip(view, "Changed"));
  await update({ impact: inspected({ revision: REV_C }) });
  assert.match(all(view), /another revision or workspace/);
  assert.equal(byTestId(view, "system-marks").length, 0);
  await update({ impact: inspected({ truncated: true }) });
  assert.match(all(view), /Partial result/);
  await update(undefined);
  assert.equal(byTestId(view, "system-marks").length, 0);
  assert.doesNotMatch(all(view), /Impact and tests for/);
  await close();
});

test("the overlay speaks German", async () => {
  const { view, i18n, close } = await mount({ changed: changes([modified]), impact: inspected() });
  await act(async () => { i18n.setLocale("de"); });
  assert.ok(chip(view, "Möglicherweise betroffen"));
  assert.match(all(view), /Auswirkungen und Tests für/);
  await act(async () => { i18n.setLocale("en"); });
  await close();
});

test("folded outside groups retain all three kinds of marks", () => {
  const files = Array.from({ length: 8 }, (_, i) => file(String(i), "one", "group" + i + "/item.ts"));
  const graph = graphOf([file("entry", "one", "src/entry.ts"), ...files]);
  graph.links = files.map(({ id }, index) => ({ source: "entry", target: id, count: 10 - index, verified: true, relations: ["imports"] }));
  const { model, view } = viewOf({ changed: changes([{ new_path: files[6].path }]),
    impact: inspected({ affected_files: files, test_candidates: [candidate("x", "one", files[7].path)] }) }, graph);
  const scene = buildScene(model, model.places.get(fileKey("entry")).parent, 0);
  const folded = scene.cards.find((item) => item.id === "elsewhere");
  assert.deepEqual(cardMarks(view, scene, folded), { changed: 1, affected: 2, test: 1 });
});

test("a partial change list discloses missing changes without disclosing paths", async () => {
  const { view, close } = await mount({ changed: new Set(), incompleteDiff: true });
  assert.match(all(view), /changed file count may be incomplete/);
  await close();
});
