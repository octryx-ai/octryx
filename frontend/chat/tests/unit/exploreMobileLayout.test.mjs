// Run: node --import ./tests/unit/register-ts.mjs --test tests/unit/exploreMobileLayout.test.mjs
//
// Explore on a phone: the filters stay inside the screen and both relationship tables read as labelled cards. The unit
// tests have no layout engine, so the style rules are checked as text and the labels as rendered output.
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import vm from "node:vm";
import { createRequire } from "node:module";
import { fileURLToPath } from "node:url";
import { test } from "node:test";
import { createElement } from "react";
import TestRenderer from "react-test-renderer";

const require = createRequire(import.meta.url);
const ts = require("typescript");
const { act } = TestRenderer;
globalThis.IS_REACT_ACT_ENVIRONMENT = true;
const SRC = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../../src");
const EXPLORE = "chat/knowledge/explore";

function loader() {
  const cache = new Map();
  const loadFile = (file) => {
    if (cache.has(file)) return cache.get(file).exports;
    const output = ts.transpileModule(fs.readFileSync(file, "utf8"), {
      compilerOptions: { module: ts.ModuleKind.CommonJS, jsx: ts.JsxEmit.ReactJSX, esModuleInterop: true },
    }).outputText;
    const module = { exports: {} };
    cache.set(file, module);
    vm.runInNewContext(output, {
      module, exports: module.exports, console, URL, URLSearchParams, setTimeout, clearTimeout,
      window: { location: { origin: "https://octryx.test" } },
      document: { activeElement: null, addEventListener() {}, removeEventListener() {} },
      require: (name) => {
        if (name.endsWith(".css")) return {};
        if (name.startsWith(".")) {
          const base = path.resolve(path.dirname(file), name);
          for (const ext of [".tsx", ".ts"]) if (fs.existsSync(base + ext)) return loadFile(base + ext);
        }
        return require(name);
      },
    });
    return module.exports;
  };
  return (relative) => loadFile(path.join(SRC, relative));
}

const fact = (extra = {}) => ({
  subject: "Entity A", relation: "REQUIRES", object: "Entity B", fact: "Entity A requires Entity B", version: "2.0",
  citation: "Guide (p. 4)", source_title: "Guide", source_url: null, section: null, ...extra,
});

function render(element) {
  let view;
  act(() => { view = TestRenderer.create(element); });
  return view;
}

const labels = (row) => row.findAllByType("td").map((cell) =>
  cell.findAll((node) => node.type === "div" && node.props["data-label"]).map((node) => node.props["data-label"]).join());

const css = fs.readFileSync(path.join(SRC, EXPLORE, "knowledge-explore.css"), "utf8");
const split = css.indexOf("@media (max-width: 40rem)");
const phone = css.slice(split);

test("every list cell carries its column's name, and an empty cell carries none", () => {
  const load = loader();
  const { DataTable } = load("layout/DataTable.ts");
  const { relationshipColumns } = load(`${EXPLORE}/relationshipColumns.tsx`);
  const columns = relationshipColumns(() => {}, "Entity");
  const rows = [{ key: "full", fact: fact() }, { key: "bare", fact: fact({ version: null }) }];
  const view = render(createElement(DataTable, { label: "Relationships", columns, rows, rowKey: (row) => row.key, onOpen() {} }));
  const [full, bare] = view.root.findByType("tbody").findAllByType("tr");
  // Copied into this realm: the columns come from the loader's own context.
  const headers = Array.from(columns, (column) => column.header);
  assert.deepEqual(labels(full), headers);
  assert.deepEqual(labels(bare), headers.map((header) => (header === "Version" ? "" : header)));
  assert.equal(full.props.tabIndex, 0, "the card stays reachable by keyboard");
  act(() => view.unmount());
});

test("the entity panel's table carries the same labels and keeps its links as buttons", () => {
  const { ExploreEntityPanel } = loader()(`${EXPLORE}/ExploreEntityPanel.tsx`);
  const picked = [];
  const noop = () => {};
  const view = render(createElement(ExploreEntityPanel, {
    entity: "Entity A", facts: [fact()], canShowGraph: true, mode: "page", onSearchFor: noop, onFindRelationships: noop,
    onShowInGraph: noop, onSelectEntity: (name) => picked.push(name), onBack: noop, onClose: noop,
  }));
  const row = view.root.findByType("tbody").findByType("tr");
  assert.deepEqual(labels(row), ["Relationship", "With", "Source"]);
  act(() => row.findByType("button").props.onClick());
  assert.deepEqual(picked, ["Entity B"]);
  act(() => view.unmount());
});

test("the entity panel keeps evidence limits and actions without explaining its own headings and buttons", () => {
  const { ExploreEntityPanel } = loader()(`${EXPLORE}/ExploreEntityPanel.tsx`);
  const noop = () => {};
  const shown = (facts) => {
    const view = render(createElement(ExploreEntityPanel, {
      entity: "Entity A", facts, canShowGraph: true, mode: "page", onSearchFor: noop, onFindRelationships: noop,
      onShowInGraph: noop, onSelectEntity: noop, onBack: noop, onClose: noop,
    }));
    const output = JSON.stringify(view.toJSON());
    act(() => view.unmount());
    return output;
  };
  const unsourced = shown([fact({ citation: "", source_title: "", source_url: null })]);
  assert.match(unsourced, /Without a source/);
  assert.doesNotMatch(unsourced, /Nothing the reader can open/);
  const empty = shown([]);
  assert.match(empty, /No loaded relationship has this entity at either end\./);
  assert.match(empty, /Find its relationships/);
  assert.doesNotMatch(empty, /searches the list for the name/);
});

test("page columns can shrink,so a wide table never pushes the filters past the screen", () => {
  assert.ok(split > 0, "the phone rules exist");
  assert.match(css.slice(0, split), /\.knowledge-explore, \.knowledge-explore__list \{ grid-template-columns: minmax\(0, 1fr\); \}/);
  assert.match(phone, /\.knowledge-explore__options \.admin-panel__field \{ flex: 1 1 100%;[^}]*min-width: 0; \}/);
  assert.match(phone, /\.knowledge-explore__field \.admin-panel__input \{ width: 100%; min-width: 0;/);
});

test("on a phone rows become cards without a minimum table width, and long names wrap", () => {
  assert.match(phone, /\.knowledge-explore \.knowledge-explore__list \.ds-table \{[^}]*display: block; min-width: 0; \}/,
    "outweighs the shared phone rule that sets a wide minimum");
  assert.match(phone, /\.ds-table__row \.ds-table__td \{[^}]*min-width: 0;[^}]*white-space: normal; overflow-wrap: anywhere;/);
  assert.match(phone, /\.knowledge-explore__cell::before \{\s*content: attr\(data-label\);/);
  assert.match(phone, /\.ds-table__td:empty \{ display: none; \}/);
  assert.match(phone, /\.knowledge-explore__statement \{ min-width: 0; \}/);
  assert.match(phone, /\.ds-panel__footer,\s*[^{]*\.ds-panel__header-actions \{ flex-wrap: wrap;/);
  assert.doesNotMatch(phone, /thead \{[^}]*display: none/, "the headers stay available to assistive technology");
});
