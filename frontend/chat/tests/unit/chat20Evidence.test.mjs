// Run: node --import ./tests/unit/register-ts.mjs --test tests/unit/chat20Evidence.test.mjs
import assert from "node:assert/strict";
import { test } from "node:test";
import { registerHooks } from "node:module";
import { readFileSync } from "node:fs";
import { transpileModule, ModuleKind, JsxEmit } from "typescript";
import { createElement } from "react";
import TestRenderer from "react-test-renderer";
import { collectCitations } from "../../src/chat/evidence/citationRows.ts";

const loader = registerHooks({
  resolve(specifier, context, nextResolve) {
    if (specifier.startsWith(".") && !/\.[a-z]+$/.test(specifier)) {
      try { return nextResolve(`${specifier}.tsx`, context); } catch { /* TS uses shared loader. */ }
    }
    return nextResolve(specifier, context);
  },
  load(url, context, nextLoad) {
    if (url.endsWith(".css")) return { format: "module", source: "", shortCircuit: true };
    if (url.endsWith(".tsx")) return { format: "module", shortCircuit: true, source: transpileModule(readFileSync(new URL(url), "utf8"), {
      compilerOptions: { module: ModuleKind.ESNext, jsx: JsxEmit.ReactJSX },
    }).outputText };
    return nextLoad(url, context);
  },
});
const { AnswerSourcesButton } = await import("../../src/chat/evidence/AnswerSourcesButton.tsx");
loader.deregister();
globalThis.IS_REACT_ACT_ENVIRONMENT = true;
const { act } = TestRenderer;

const ORIGIN = "http://localhost:8090";
const EVIDENCE = "/api/v1/workspaces/w/knowledge/evidence/e";
const link = (href, label, statement = "") => ({
  getAttribute: () => href, textContent: label, closest: () => ({ textContent: statement }),
});
const collect = (...links) => collectCitations({ querySelectorAll: () => links }, ORIGIN);
const text = (node) => (typeof node === "string" ? node : (node.children ?? []).map(text).join(""));

test("rows keep citation order and the numbers used in the answer", () => {
  const { rows } = collect(
    link("https://example.org/b", "[2]", "Second claim [2]"),
    link("https://example.org/a", "1", "First claim 1"),
    link("https://example.org/b", "[4]", "Later claim [4]"),
    link("https://example.org/c", "Guide", "See the Guide for details"),
  );
  assert.deepEqual(rows.map((row) => [row.url, row.number]), [
    ["https://example.org/b", "[2], [4]"],
    ["https://example.org/a", "[1]"],
    ["https://example.org/c", "–"],
  ]);
  assert.deepEqual(rows[0].statements, ["Second claim [2]", "Later claim [4]"]);
});

test("without markers the rows are numbered in citation order", () => {
  const { rows } = collect(link("https://example.org/b", "B"), link("https://example.org/a", "A"));
  assert.deepEqual(rows.map((row) => row.number), ["1", "2"]);
});

test("a marker is never the title when a name or an address is available", () => {
  const { rows } = collect(
    link("https://example.org/a", "[1]", "Claim"), link("https://example.org/a", "Setup guide", "Setup guide"),
    link("https://example.org/docs/release%20notes.html", "[2]"), link("https://example.org/", "[3]"),
    link(EVIDENCE, "[4]"),
  );
  assert.deepEqual(rows.map((row) => row.title), ["Setup guide", "release notes.html", "example.org", "Workspace knowledge source"]);
});

test("locations name supplied lines, pages and sections and survive bad encoding", () => {
  const { rows } = collect(
    link("https://example.org/code#L10-L20", "Code"), link("https://example.org/code#L7", "Line"),
    link("https://example.org/a.pdf#page=3", "PDF"), link("https://example.org/a#set-up", "Section"),
    link("https://example.org/%E0%A4%A", "[1]"), link(`${EVIDENCE}#page=2`, "Record"), link(EVIDENCE, "Plain"),
  );
  assert.deepEqual(rows.map((row) => row.location), [
    "example.org/code · Lines 10–20", "example.org/code · Line 7", "example.org/a.pdf · Page 3",
    "example.org/a · Section set-up", "example.org/%E0%A4%A", "Workspace knowledge · Page 2", "Workspace knowledge",
  ]);
});

test("only workspace knowledge addresses on this origin are evidence links", () => {
  const { rows } = collect(
    link(EVIDENCE, "Record"),
    link(`${ORIGIN}/api/v1/workspaces/w/settings`, "Settings"),
    link(`https://example.org${EVIDENCE}`, "Lookalike"),
  );
  assert.deepEqual(rows.map((row) => row.evidence), [true, false, false]);
  assert.equal(rows[1].location, "localhost/api/v1/workspaces/w/settings");
});

test("a statement appears once and only when the answer supplies one", () => {
  const { rows } = collect(
    link("https://example.org/a", "Guide", "[1] Guide."),
    link("https://example.org/b", "[2]", "Same  claim [2]"), link("https://example.org/b", "[2]", "Same claim [2]"),
  );
  assert.deepEqual(rows.map((row) => row.statements), [[], ["Same claim [2]"]]);
});

test("unsafe links stay out of the rows and are counted", () => {
  const result = collect(link("javascript:alert(1)", "[1]", "Bad"), link("https://example.org?token=x", "[2]", "Secret"));
  assert.deepEqual(result, { rows: [], excluded: 2, truncated: false });
  assert.deepEqual(collectCitations(null, ORIGIN), { rows: [], excluded: 0, truncated: false });
});

function mount(links) {
  const previous = { observer: globalThis.MutationObserver, window: globalThis.window };
  const handlers = {};
  const focusCalls = [];
  const body = { addEventListener: (type, handler) => { handlers[type] = handler; }, removeEventListener() {} };
  const article = { querySelector: () => body, querySelectorAll: () => links };
  const item = { scrollIntoView() {}, querySelector: () => ({ focus: () => focusCalls.push("link") }) };
  const dialog = { open: false, showModal() { this.open = true; }, close() {}, querySelector: () => item };
  globalThis.window = { location: { origin: ORIGIN } };
  globalThis.MutationObserver = class { observe() {} disconnect() {} };
  let view;
  act(() => { view = TestRenderer.create(createElement(AnswerSourcesButton, { contentKey: "answer" }), {
    createNodeMock: (element) => element.type === "button" ? { closest: () => article } : element.type === "dialog" ? dialog : {},
  }); });
  return { view, handlers, focusCalls, restore() {
    act(() => view.unmount());
    globalThis.MutationObserver = previous.observer;
    globalThis.window = previous.window;
  } };
}

test("the drawer uses the Foundry list and separates evidence links from unverified links", () => {
  const { view, restore } = mount([link(EVIDENCE, "Record", "Claim one"), link("https://example.org/a", "Guide", "Claim two")]);
  try {
    const rows = view.root.findAll((node) => node.type === "tr" && node.props.className === "fdy-list__row");
    assert.equal(rows.length, 2);
    assert.match(text(rows[0]), /Evidence link/);
    assert.doesNotMatch(text(rows[0]), /Unverified/);
    assert.match(text(rows[1]), /Unverified link/);
    assert.match(text(rows[1]), /Claim two/);
    assert.match(text(view.root), /Neither kind confirms that a statement is correct/);
    for (const anchor of view.root.findAllByType("a")) {
      assert.deepEqual([anchor.props.target, anchor.props.rel], ["_blank", "noopener noreferrer"]);
    }
  } finally { restore(); }
});

test("a marker click highlights its source and moves keyboard focus to it", () => {
  const marker = link("https://example.org/a", "[1]", "Claim");
  const { view, handlers, focusCalls, restore } = mount([marker]);
  try {
    act(() => handlers.click({ target: { closest: () => marker }, preventDefault() {} }));
    assert.deepEqual(focusCalls, ["link"]);
    assert.equal(view.root.findAll((node) => node.props["aria-current"] === "true").length, 1);
  } finally { restore(); }
});

test("an answer without sources shows one clear empty message", () => {
  const { view, restore } = mount([]);
  try {
    assert.match(text(view.root), /Sources · none cited/);
    assert.equal(text(view.root).split("No openable source links were cited in this answer.").length, 2);
    assert.equal(view.root.findAllByType("table").length, 0);
  } finally { restore(); }
});
