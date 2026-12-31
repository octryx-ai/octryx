// Run: node --import ./tests/unit/register-ts.mjs --test tests/unit/systemMap.test.mjs
import assert from "node:assert/strict";
import fs from "node:fs";
import { createRequire } from "node:module";
import path from "node:path";
import { test } from "node:test";
import { fileURLToPath } from "node:url";
import vm from "node:vm";
import { createElement } from "react";
import TestRenderer from "react-test-renderer";

import { columnsFor, layoutScene, nextCard } from "../../src/chat/coding/map/systemMapLayout.ts";
import { buildSystem, fileKey, homeOf, searchPlaces } from "../../src/chat/coding/map/systemMapModel.ts";
import {
  buildScene, drawnLines, ELSEWHERE, LINE_LIMIT, OUTSIDE_LIMIT, PAGE_SIZE, pageOf, REST,
} from "../../src/chat/coding/map/systemMapScene.ts";
import { REV_A, REV_B, act, buttonNamed, byTestId, click, words } from "./codeMapSupport.mjs";

const repo = (id, revision = REV_A, extra = {}) => ({ id, name: `${id}-name`, revision, state: "ready", ...extra });
const file = (id, repository, filePath, revision = REV_A) => ({ id, repository, revision, path: filePath });
const link = (source, target, extra = {}) => ({ source, target, count: 1, verified: true, relations: ["imports"], ...extra });
const graphOf = (repositories, files, links = []) =>
  ({ workspace_id: "w", status: "ready", limits_reached: [], repositories, files, links });

const twoRepositories = () => graphOf([repo("web"), repo("api", REV_B)], [
  file("page", "web", "src/pages/page.ts"), file("client", "web", "src/lib/client.ts"),
  file("route", "api", "app/routes/route.py", REV_B), file("store", "api", "app/store/store.py", REV_B),
], [
  link("page", "client"), link("client", "route", { count: 3, verified: false, relations: ["consumes"] }),
  link("client", "route", { count: 2 }), link("route", "store"),
]);
const manyFiles = (count) => Array.from({ length: count }, (_, index) => file(`f${index}`, "web", `src/f${String(index).padStart(5, "0")}.ts`));

test("the same path in another repository or revision stays another place", () => {
  const model = buildSystem(graphOf([repo("web"), repo("api")], [
    file("a", "web", "src/x.ts"), file("b", "api", "src/x.ts"), file("c", "api", "src/x.ts", REV_B)]));
  assert.deepEqual(model.root.children.map((item) => [item.repository, item.revision, item.files]).sort(),
    [["api", REV_A, 1], ["api", REV_B, 1], ["web", REV_A, 1]]);
});

test("folder chains fold, and a repository without files stays visible", () => {
  const model = buildSystem(graphOf([repo("web"), repo("empty", null, { state: "not_indexed" })], [
    file("a", "web", "src/main/a.ts"), file("b", "web", "src/main/deep/er/b.ts"), file("c", "web", "src/main/deep/er/c.ts")]));
  const web = model.root.children.find((item) => item.repository === "web");
  assert.equal(web.path, "src/main");
  assert.deepEqual(web.children.map((item) => item.label).sort(), ["a.ts", "deep/er"]);
  assert.equal(model.root.children.find((item) => item.repository === "empty").files, 0);
  assert.equal(homeOf(model), model.root);
});

test("lines run from the dependent to its target, split by evidence, and unknown ends are not guessed", () => {
  const data = twoRepositories();
  data.links.push(link("client", "gone"), link("page", "page"));
  const model = buildSystem(data);
  const { lines } = buildScene(model, model.root, 0);
  const label = (id) => model.places.get(id).repository;
  assert.deepEqual(lines.map((line) => [label(line.from), label(line.to), line.verified, line.count, line.crossing]),
    [["web", "api", false, 3, 3], ["web", "api", true, 2, 2]]);
  assert.equal(model.links.length, 4);
  const web = model.root.children.find((item) => item.repository === "web");
  assert.deepEqual([web.outgoing, web.incoming, web.crossing], [5, 0, 5]);
});

test("a link known only from a pinned revision is drawn but not counted as a dependency", () => {
  const files = [file("deploy", "web", "deploy.yaml"), file("route", "api", "route.py", REV_B)];
  const countsFor = (relations) => {
    const model = buildSystem(graphOf([repo("web"), repo("api", REV_B)], files, [link("deploy", "route", { verified: false, relations })]));
    const [web, api] = ["web", "api"].map((id) => model.root.children.find((item) => item.repository === id));
    assert.equal(buildScene(model, model.root, 0).lines.length, 1);
    return [web.outgoing, web.crossing, api.incoming, api.crossing];
  };
  assert.deepEqual(countsFor(["revision_pin"]), [0, 0, 0, 0]);
  assert.deepEqual(countsFor(["consumes", "revision_pin"]), [1, 1, 1, 1]);
  assert.deepEqual(countsFor([]), [1, 1, 1, 1]);
});

test("inside a repository, other repositories stay connected as outside cards", () => {
  const model = buildSystem(twoRepositories());
  const web = model.root.children.find((item) => item.repository === "web");
  const scene = buildScene(model, web, 0);
  assert.deepEqual(scene.cards.map((card) => [card.place.label, card.inside]), [["lib", true], ["pages", true], ["api-name", false]]);
  assert.deepEqual(scene.lines.map((line) => line.count), [3, 2, 1]);
});

test("a large folder is bounded, keeps its links and reaches every file by page and search", () => {
  const files = manyFiles(3000);
  const links = files.slice(1).map((item) => link(item.id, "f0"));
  const model = buildSystem(graphOf([repo("web")], files, links));
  const scope = homeOf(model);
  assert.equal(scope.repository, "web");
  const first = buildScene(model, scope, 0);
  assert.equal(first.cards.length, PAGE_SIZE + 1);
  assert.equal(first.lines.reduce((sum, line) => sum + line.count, 0), 2999, "hidden files keep their links at the rest card");
  assert.ok(first.lines.some((line) => line.from === REST));
  const reached = new Set();
  for (let page = 0; page < first.pages; page += 1) {
    buildScene(model, scope, page).cards.forEach((card) => { if (card.place) reached.add(card.id); });
  }
  assert.equal(reached.size, 3000);
  const [found] = searchPlaces(model, "web f02999");
  assert.equal(found.id, fileKey("f2999"));
  assert.ok(buildScene(model, scope, pageOf(scope, found)).cards.some((card) => card.id === found.id));
});

test("many outside places are collected in one card without losing links", () => {
  const others = Array.from({ length: OUTSIDE_LIMIT + 5 }, (_, index) => file(`o${index}`, "web", `src/o${index}/x.ts`));
  const files = [file("a", "web", "src/core/a.ts"), file("b", "web", "src/core/b.ts"), ...others];
  const model = buildSystem(graphOf([repo("web")], files, others.map((item) => link("a", item.id))));
  const scene = buildScene(model, model.places.get(fileKey("a")).parent, 0);
  assert.equal(scene.cards.find((card) => card.id === ELSEWHERE).count, 5);
  assert.equal(scene.lines.reduce((sum, line) => sum + line.count, 0), others.length);
});

test("the drawing is bounded, and the lines of the chosen card come first", () => {
  const lines = Array.from({ length: LINE_LIMIT + 10 }, (_, index) => ({ id: `l${index}`, from: `a${index}`, to: "b" }));
  const drawn = drawnLines(lines, `a${LINE_LIMIT + 9}`);
  assert.equal(drawn.length, LINE_LIMIT);
  assert.equal(drawn[0].id, `l${LINE_LIMIT + 9}`);
});

test("cards never overlap, users stand above what they use, and a phone gets one column", () => {
  assert.deepEqual([columnsFor(350), columnsFor(700), columnsFor(4000)], [1, 2, 4]);
  const model = buildSystem(twoRepositories());
  const web = model.root.children.find((item) => item.repository === "web");
  const scene = buildScene(model, web, 0);
  const [lib, pages] = web.children;
  for (const columns of [1, 2, 4]) {
    const layout = layoutScene(scene, columns);
    const boxes = [...layout.cards.values()];
    boxes.forEach((box, index) => {
      assert.ok(box.x >= 0 && box.y >= 0 && box.x + box.width <= layout.width && box.y + box.height <= layout.height);
      boxes.slice(index + 1).forEach((other) => assert.ok(box.x + box.width <= other.x || other.x + other.width <= box.x
        || box.y + box.height <= other.y || other.y + other.height <= box.y));
    });
    assert.ok(layout.cards.get(pages.id).y < layout.cards.get(lib.id).y);
    assert.equal(layout.curves.size, scene.lines.length);
    assert.equal(nextCard(layout, pages.id, "ArrowDown"), lib.id);
    assert.equal(nextCard(layout, pages.id, "ArrowUp"), null);
  }
  assert.ok(layoutScene(scene, 1).width <= 300, "one column fits a 390 px page without zooming out");
});

test("a dependency cycle still gets a layout", () => {
  const files = manyFiles(3);
  const model = buildSystem(graphOf([repo("web")], files, [link("f0", "f1"), link("f1", "f2"), link("f2", "f0")]));
  const layout = layoutScene(buildScene(model, homeOf(model), 0), 4);
  assert.equal(new Set([...layout.cards.values()].map((box) => box.y)).size, 3);
});

function loadMap(Viewport) {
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
      if (wanted === "./ArchitectureViewport") return { ArchitectureViewport: Viewport };
      if (!wanted.startsWith(".")) return require(wanted);
      const base = path.resolve(path.dirname(name), wanted);
      return load([".tsx", ".ts"].map((extension) => base + extension).find((candidate) => fs.existsSync(candidate)));
    });
    return module.exports;
  };
  const at = (name) => load(fileURLToPath(new URL(`../../src/${name}`, import.meta.url)));
  return { SystemMap: at("chat/coding/map/SystemMap.tsx").SystemMap, i18n: at("i18n/index.ts") };
}

async function mount(graph, selectedId) {
  let focus;
  const inspected = [];
  const { SystemMap, i18n } = loadMap((props) => { focus = props.focus; return createElement("div", null, props.children); });
  const element = (data, id) => createElement(SystemMap, { graph: data, selectedId: id, onInspect: (item) => inspected.push(item) });
  let view;
  await act(async () => { view = TestRenderer.create(element(graph, selectedId)); });
  return { view, inspected, i18n, focus: () => focus, update: (data, id) => act(async () => { view.update(element(data, id)); }),
    close: () => act(async () => { view.unmount(); }) };
}

const card = (view, name) => byTestId(view, "system-card").find((item) => words(item.findByType("strong")) === name);
const mainButton = (view, name) => card(view, name).findAllByType("button")[0];
const title = (view) => words(view.root.findByType("h2"));
const details = (view) => words(view.root.findByType("h3"));
const find = (view, value) => act(async () => { view.root.findByProps({ type: "search" }).props.onChange({ target: { value } }); });

test("drilling down and choosing a file only inspects on the explicit action", async () => {
  const { view, inspected, focus, close } = await mount(twoRepositories());
  assert.equal(title(view), "All repositories");
  await click(mainButton(view, "web-name"));
  await click(mainButton(view, "lib"));
  assert.equal(title(view), "lib");
  const before = focus();
  await click(mainButton(view, "client.ts"));
  assert.equal(details(view), "client.ts");
  assert.equal(focus(), before, "a choice on the map does not move the viewport");
  assert.deepEqual(inspected, []);
  await click(buttonNamed(view, "Inspect file"));
  assert.deepEqual(inspected.map((item) => item.id), ["client"]);
  await click(buttonNamed(view, "All repositories"));
  assert.equal(title(view), "All repositories");
  await close();
});

test("a connection between repositories lists its files and evidence without the drawing", async () => {
  const { view, close } = await mount(twoRepositories());
  const rows = view.root.findAll((item) => item.type === "button" && words(item).startsWith("web-name → api-name"));
  assert.deepEqual(rows.map((item) => [words(item).includes("Not verified"), words(item).includes("Verified in code")]), [[true, false], [false, true]]);
  await click(rows[0]);
  assert.equal(details(view), "web-name → api-name");
  const target = view.root.findAll((item) => item.type === "button" && words(item).startsWith("route.py"));
  assert.equal(target.length, 1);
  await click(target[0]);
  assert.deepEqual([title(view), details(view)], ["routes", "route.py"]);
  await close();
});

test("search opens a file in a large folder while the number of cards stays bounded", async () => {
  const { view, focus, close } = await mount(graphOf([repo("web")], manyFiles(2000)));
  const before = focus();
  const toggle = view.root.findByProps({ className: "system-map__button system-map__find" });
  const search = view.root.findByProps({ role: "search" });
  assert.equal(search.props.hidden, true);
  assert.equal(toggle.props["aria-controls"], search.props.id);
  await click(toggle);
  assert.equal(search.props.hidden, false);
  await find(view, "f01999");
  await act(async () => search.props.onKeyDown({ key: "Escape", preventDefault() {}, stopPropagation() {} }));
  assert.equal(toggle.props["aria-expanded"], false);
  assert.equal(view.root.findByProps({ type: "search" }).props.value, "");
  await click(toggle);
  await find(view, "f01999");
  await click(view.root.findAll((item) => item.type === "button" && words(item).startsWith("f01999.ts"))[0]);
  assert.equal(toggle.props["aria-expanded"], false);
  assert.equal(mainButton(view, "f01999.ts").props["aria-pressed"], true);
  assert.ok(byTestId(view, "system-card").length <= PAGE_SIZE + 1);
  assert.notEqual(focus(), before);
  await close();
});

test("the host's choice opens its folder, and a reload keeps the position", async () => {
  const { view, update, close } = await mount(twoRepositories(), "store");
  assert.deepEqual([title(view), details(view)], ["store", "store.py"]);
  await update(twoRepositories(), "store");
  assert.equal(title(view), "store");
  await update(twoRepositories(), "page");
  assert.deepEqual([title(view), details(view)], ["pages", "page.ts"]);
  await update(graphOf([repo("other")], [file("new", "other", "new.ts")]), "page");
  assert.equal(title(view), "other-name");
  await update(graphOf([], []), undefined);
  assert.match(words(view.root.findByType("p")), /no files/);
  await close();
});

test("the map speaks German", async () => {
  const { view, i18n, close } = await mount(twoRepositories(), "client");
  await act(async () => { i18n.setLocale("de"); });
  assert.ok(buttonNamed(view, "Datei untersuchen"));
  assert.ok(buttonNamed(view, "Alle Repositories"));
  await act(async () => { i18n.setLocale("en"); });
  await close();
});
