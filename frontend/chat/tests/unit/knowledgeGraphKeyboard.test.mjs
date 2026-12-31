import assert from "node:assert/strict";
import fs from "node:fs";
import { test } from "node:test";
import { CANVAS_TEXT } from "../../src/admin/components/entityGraph/kgCanvasText.ts";
import { handleCanvasKey } from "../../src/admin/components/entityGraph/kgCanvasModel.ts";

function press(key, { nodeId = "", selectedId = "", ...modifiers } = {}) {
  const calls = [];
  const record = (name) => (...args) => { calls.push([name, ...args]); };
  const event = {
    key, ...modifiers, preventDefault: record("prevent"),
    target: { closest: () => (nodeId ? { getAttribute: () => nodeId } : null) },
  };
  handleCanvasKey(event, {
    flow: { zoomIn: record("zoomIn"), zoomOut: record("zoomOut"), fitView: record("fit"),
      getViewport: () => ({ x: 0, y: 0, zoom: 1 }), setViewport: record("pan") },
    onSelect: record("select"), onExpand: record("expand"), onClear: record("clear"), selectedId, fit: {},
  });
  return calls;
}

test("browser shortcuts such as page zoom are left alone", () => {
  for (const modifier of ["ctrlKey", "metaKey", "altKey"]) {
    for (const key of ["+", "-", "0", "e", "ArrowLeft"]) {
      assert.deepEqual(press(key, { selectedId: "a", [modifier]: true }), [], `${modifier} ${key}`);
    }
  }
});

test("Enter and Space select the focused entity; Space elsewhere keeps its default", () => {
  for (const key of ["Enter", " "]) assert.deepEqual(press(key, { nodeId: "a" }), [["prevent"], ["select", "a"]]);
  assert.deepEqual(press(" "), []);
});

test("arrow keys pan while an entity has focus", () => {
  const calls = press("ArrowLeft", { nodeId: "a" });
  assert.deepEqual(calls[1].slice(0, 2), ["pan", { x: 80, y: 0, zoom: 1 }]);
});

test("the canvas itself takes focus, shows it and names the panning keys", () => {
  const read = (file) => fs.readFileSync(new URL(`../../src/admin/components/entityGraph/${file}`, import.meta.url), "utf8");
  const canvas = read("KnowledgeGraphCanvas.tsx");
  assert.match(canvas, /role="application" tabIndex=\{0\}/);
  assert.match(canvas, /aria-label=\{labels\.canvas\}/);
  assert.match(CANVAS_TEXT.en.canvas, /^Knowledge graph\..*arrow keys pan/);
  assert.match(CANVAS_TEXT.de.canvas, /^Wissensgraph\..*Pfeiltasten verschieben/);
  assert.deepEqual(Object.keys(CANVAS_TEXT.de.flow), Object.keys(CANVAS_TEXT.en.flow));
  const css = read("knowledge-graph.css");
  assert.match(css, /\.kg-canvas:focus-visible \{[^}]*box-shadow/);
});

test("Advanced opens inside the graph's width when the bar wraps", () => {
  const css = fs.readFileSync(new URL("../../src/admin/components/entityGraph/knowledge-graph.css", import.meta.url), "utf8");
  assert.match(css, /\.kg-bar__row > \.kg-bar__actions \{ margin-left: auto; \}/);
  assert.match(css, /\.kg-advanced__panel \{[^}]*max-width: 100cqw/);
});
