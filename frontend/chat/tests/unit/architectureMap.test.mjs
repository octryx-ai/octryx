// Run: node --import ./tests/unit/register-ts.mjs --test tests/unit/architectureMap.test.mjs
import assert from "node:assert/strict";
import fs from "node:fs";
import { createRequire } from "node:module";
import path from "node:path";
import { test } from "node:test";
import { fileURLToPath } from "node:url";
import vm from "node:vm";
import { createElement } from "react";
import TestRenderer from "react-test-renderer";

import { layoutArchitecture, pathBox, ROW_LIMIT } from "../../src/chat/coding/map/architectureLayout.ts";
import { buildArchitecture } from "../../src/chat/coding/map/architectureModel.ts";
import { REV_A, REV_B, act, buttonNamed, byTestId, chain, click, crossRepositoryImpact, impact, node, words } from "./codeMapSupport.mjs";

const NONE = new Set();
const everyModule = (model) => new Set(model.modules.map((module) => module.id));
const layoutOf = (model, extra = {}) => layoutArchitecture(model, { open: NONE, full: NONE, path: null, ...extra });
const link = (id, source, target, relation = "calls", confidence = "EXTRACTED") =>
  ({ id, source_node_id: source, target_node_id: target, relation, confidence, line: 1 });

/** Names the ends of the drawn lines by their last path part, whether a file or a module. */
function drawn(model, layout) {
  const label = (id) => JSON.parse(id).join(":").replaceAll(REV_A, "A").replaceAll(REV_B, "B");
  return layout.bundles.map((bundle) => [label(bundle.from), label(bundle.to), bundle.links.length]).sort();
}

test("the same path in another repository or revision is another file, module and group", () => {
  const same = { path: "src/core/index.ts" };
  const start = node("start", "one", REV_A, same);
  const others = [node("other", "two", REV_A, same), node("newer", "two", REV_B, same)];
  const model = buildArchitecture(impact("w", { seed_ids: ["start"], nodes: [...others, start],
    paths: others.map((item) => chain(item, ["start", item.id], ["imports"], ["EXTRACTED"], "static")) }));
  assert.deepEqual(model.groups.map((group) => [group.repository, group.revision]), [["one", REV_A], ["two", REV_A], ["two", REV_B]]);
  assert.equal(model.modules.length, 3);
  assert.equal(model.files.size, 3);
  assert.deepEqual(drawn(model, layoutOf(model)), [["one:A:src/core", "two:A:src/core", 1], ["one:A:src/core", "two:B:src/core", 1]]);
});

test("modules are the real directories, including the repository root", () => {
  const files = ["main.ts", "src/a/x.ts", "src/a/y.ts", "src/a/deep/x.ts"].map((file, index) => node(`n${index}`, "one", REV_A, { path: file }));
  const model = buildArchitecture(impact("w", { seed_ids: ["n0"], nodes: files }));
  assert.deepEqual(model.modules.map((module) => [module.directory, module.files.map((file) => file.name)]),
    [["", ["main.ts"]], ["src/a", ["x.ts", "y.ts"]], ["src/a/deep", ["x.ts"]]]);
});

test("lines run from the change to its dependents and split into files when modules open", () => {
  const model = buildArchitecture(crossRepositoryImpact("w"));
  assert.deepEqual(model.columns, [0, 1, null], "a test that no path reaches has its own column");
  assert.deepEqual(drawn(model, layoutOf(model)), [["one:A:src", "one:A:tests", 1], ["one:A:src", "two:B:src", 1]]);
  const layout = layoutOf(model, { open: everyModule(model), path: model.paths.get("page") });
  assert.deepEqual(drawn(model, layout), [
    ["one:A:src/api.py", "one:A:src/handler.py", 1], ["one:A:src/api.py", "two:B:src/client.py", 1],
    ["one:A:src/handler.py", "one:A:tests/test_handler.py", 1], ["two:B:src/client.py", "two:B:src/page.py", 1]]);
  assert.deepEqual(layout.bundles.filter((bundle) => bundle.onPath).flatMap((bundle) => bundle.links.map((item) => item.id)),
    ["edge-client", "edge-page"]);
});

test("additional links are aggregated once, and one uncertain link keeps the line uncertain", () => {
  const data = crossRepositoryImpact("w");
  data.edges.push(link("extra", "page", "handler"), link("back", "api", "page"), link("extra", "page", "handler"), link("lost", "gone", "api"));
  const model = buildArchitecture(data);
  const bundles = layoutOf(model).bundles;
  const [forward] = bundles.filter((bundle) => bundle.links.some((item) => item.id === "extra"));
  assert.deepEqual(forward.links.map((item) => item.id), ["edge-client", "extra"]);
  assert.equal(forward.verified, false);
  const [back] = bundles.filter((bundle) => bundle.links.some((item) => item.id === "back"));
  assert.deepEqual([back.from, back.to, back.verified], [forward.to, forward.from, true], "the opposite direction is its own line");
  assert.ok(model.links.every((item) => item.id !== "lost"), "an edge without both ends is not guessed");
});

test("evidence, distance and tests stay with their file", () => {
  const model = buildArchitecture(crossRepositoryImpact("w"));
  const facts = Object.fromEntries([...model.files.values()].map((file) => [file.name, [file.distance, file.level, file.test, file.target]]));
  assert.deepEqual(facts, {
    "api.py": [0, null, false, null], "handler.py": [1, "verified", false, "handler"], "client.py": [1, "partial", false, "client"],
    "page.py": [2, "unknown", false, "page"], "test_handler.py": [null, null, true, "handler"],
  });
  const tested = model.links.find((item) => item.id === "t1");
  assert.equal(tested.from, model.fileOf.get("handler"));
  assert.equal(tested.source, tested.from);
});

test("long modules are cut visibly, and files on the chosen path always keep a row", () => {
  const start = node("start", "one");
  const many = Array.from({ length: 30 }, (_, index) => node(`f${String(index).padStart(2, "0")}`, "two", REV_B));
  const model = buildArchitecture(impact("w", { seed_ids: ["start"], nodes: [start, ...many],
    paths: many.map((item) => chain(item, ["start", item.id], ["calls"], ["EXTRACTED"], "static")) }));
  const open = everyModule(model);
  const card = (extra) => layoutOf(model, { open, ...extra }).modules.find((placed) => placed.module.files.length === 30);
  assert.deepEqual([card().rows.length, card().hidden], [ROW_LIMIT, 30 - ROW_LIMIT]);
  assert.ok(card({ path: model.paths.get("f29") }).rows.some((file) => file.nodeIds.includes("f29")));
  assert.equal(card({ full: open }).hidden, 0);
  const layout = layoutOf(model, { open });
  assert.equal(layout.bundles.flatMap((bundle) => bundle.links).length, 30, "hidden files keep their links at the module");
});

test("cards never overlap and stay inside their repository and the world", () => {
  const model = buildArchitecture(crossRepositoryImpact("w"));
  const layout = layoutOf(model, { open: everyModule(model) });
  const inside = (inner, outer) => inner.x >= outer.x && inner.y >= outer.y
    && inner.x + inner.width <= outer.x + outer.width && inner.y + inner.height <= outer.y + outer.height;
  layout.groups.forEach(({ box }) => assert.ok(inside(box, { x: 0, y: 0, width: layout.width, height: layout.height })));
  layout.modules.forEach(({ module, box }, index) => {
    assert.ok(inside(box, layout.groups.find(({ group }) => group.id === module.group).box));
    layout.modules.slice(index + 1).forEach(({ box: other }) => assert.ok(
      box.x + box.width <= other.x || other.x + other.width <= box.x || box.y + box.height <= other.y || other.y + other.height <= box.y));
  });
  assert.equal(pathBox(model, layout, null), null);
});

function loadMap(Viewport) {
  const require = createRequire(import.meta.url);
  const ts = require("typescript");
  const cache = new Map();
  const load = (file) => {
    if (cache.has(file)) return cache.get(file).exports;
    const module = { exports: {} };
    cache.set(file, module);
    const code = ts.transpileModule(fs.readFileSync(file, "utf8"), { compilerOptions: {
      module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022, jsx: ts.JsxEmit.ReactJSX, esModuleInterop: true } }).outputText;
    vm.runInThisContext(`(function (module, exports, require) {${code}\n})`, { filename: file })(module, module.exports, (name) => {
      if (name.endsWith(".css")) return {};
      if (name === "./ArchitectureViewport") return { ArchitectureViewport: Viewport };
      if (!name.startsWith(".")) return require(name);
      const base = path.resolve(path.dirname(file), name);
      return load([".tsx", ".ts"].map((extension) => base + extension).find((candidate) => fs.existsSync(candidate)));
    });
    return module.exports;
  };
  return load(fileURLToPath(new URL("../../src/chat/coding/map/ArchitectureMap.tsx", import.meta.url))).ArchitectureMap;
}

async function mount(data, current, repositoryName = (id) => `${id}-name`) {
  let focus;
  const chosen = [];
  const ArchitectureMap = loadMap((props) => { focus = props.focus; return createElement("div", null, props.children); });
  const element = (next) => createElement(ArchitectureMap, { impact: data, repositoryName, current: next, onSelect: (id) => chosen.push(id) });
  let view;
  await act(async () => { view = TestRenderer.create(element(current)); });
  return { view, chosen, focus: () => focus, choose: (id) => act(async () => { view.update(element(id)); }),
    close: () => act(async () => { view.unmount(); }) };
}

const fileRow = (view, name) => byTestId(view, "architecture-file").find((item) => words(item).includes(name));

test("a file row chooses a valid impact path; the start is no choice", async () => {
  const { view, chosen, choose, close } = await mount(crossRepositoryImpact("w"), "client");
  assert.equal(fileRow(view, "client.py").props["aria-pressed"], true);
  assert.equal(fileRow(view, "api.py").type, "div");
  await click(fileRow(view, "page.py"));
  await click(fileRow(view, "test_handler.py"));
  assert.deepEqual(chosen, ["page", "handler"]);
  await choose("page");
  assert.equal(fileRow(view, "page.py").props["aria-pressed"], true);
  assert.equal(byTestId(view, "architecture-link").filter((item) => item.props.className.includes("is-on-path")).length, 2);
  await close();
});

test("collapsing and choosing on the map keep the viewport; a choice from outside moves it", async () => {
  const { view, focus, choose, close } = await mount(crossRepositoryImpact("w"), "client");
  const first = focus();
  assert.ok(first.width > 0);
  await click(fileRow(view, "handler.py"));
  await choose("handler");
  assert.equal(focus(), first);
  await click(buttonNamed(view, "Collapse all"));
  assert.equal(byTestId(view, "architecture-file").length, 0);
  assert.equal(focus(), first);
  await choose("page");
  assert.notEqual(focus(), first);
  assert.ok(fileRow(view, "page.py"), "the module of the chosen file opens");
  await close();
});

test("repositories with the same name stay distinguishable", async () => {
  const { view, close } = await mount(crossRepositoryImpact("w"), "client", () => "shared");
  assert.deepEqual(byTestId(view, "architecture-group").map((item) => words(item.findByType("strong"))), ["shared (one)", "shared (two)"]);
  await close();
});
