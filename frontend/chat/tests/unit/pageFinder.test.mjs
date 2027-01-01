// Run: node --import ./tests/unit/register-ts.mjs --test tests/unit/pageFinder.test.mjs
import assert from "node:assert/strict";
import { test } from "node:test";
import { createElement } from "react";
import TestRenderer from "react-test-renderer";
import { PageFinderContext, usePageFinder } from "../../src/features/extensions/pageFinder.ts";
import { createPageFinder } from "../../src/features/extensions/pageFinderRegistry.ts";

globalThis.IS_REACT_ACT_ENVIRONMENT = true;
const { act } = TestRenderer;

const page = (over = {}) => ({
  id: "sample.runs", area: "work", params: { work_view: "runs" }, label: { en: "Sample runs", de: "Beispielläufe" },
  keywords: { en: ["progress"], de: ["Größe"] }, ...over,
});
const contribution = (pages = [page()], over = {}) => ({
  id: "sample.navigation", version: 1, slot: "workspace.navigation", pages, ...over,
});
const input = (over = {}) => ({
  isAdmin: false, canReadWork: true, canManageWork: false, workspaceId: "w1", locale: "en", query: "sample", ...over,
});
const ids = (finder, over) => finder.find(input(over)).map((match) => match.id);

test("a match carries the localized label and the host's area and params", () => {
  const finder = createPageFinder([contribution()]);
  assert.deepEqual(finder.rejected, []);
  assert.deepEqual(finder.find(input()), [
    { id: "sample.runs", label: "Sample runs", area: "work", params: { work_view: "runs" } },
  ]);
  assert.equal(finder.find(input({ locale: "de" }))[0].label, "Beispielläufe");
});

test("an empty query finds nothing; words match both languages without case or accents", () => {
  const finder = createPageFinder([contribution()]);
  for (const query of ["", "   ", "\n\t", undefined, null]) assert.deepEqual(ids(finder, { query }), []);
  for (const query of ["RUNS", "runs sample", "beispiellaufe", "prog", "GROSSE", "größe"]) {
    assert.deepEqual(ids(finder, { query }), ["sample.runs"], query);
  }
  assert.deepEqual(ids(finder, { query: "sample missing" }), []);
  assert.deepEqual(ids(finder, { locale: "fr" }), []);
});

test("a page named like the query stands before a page only related to it", () => {
  const finder = createPageFinder([contribution([
    page({ id: "related", label: { en: "Other", de: "Anderes" }, keywords: { en: ["sample"], de: [] } }), page(),
  ])]);
  assert.deepEqual(ids(finder), ["sample.runs", "related"]);
});

test("only exact pages of the app are accepted", () => {
  const targets = [
    { area: "unknown" }, { area: "https://example.test" }, { area: "javascript:alert(1)" }, { area: undefined },
    { area: "__proto__", params: {} }, { params: {} }, { params: null }, { params: [] }, { params: "work_view=runs" },
    { params: { work_view: "missing" } }, { params: { work_view: "https://example.test" } }, { params: { work_view: ["runs"] } },
    { params: { work_view: null } }, { params: { work_view: { toJSON: () => "runs" } } },
    { params: { work_view: "runs", workspace_id: "other" } }, { params: { work_view: "runs", return_to: "//example.test" } },
    { params: { url: "https://example.test/repo.git" } }, { area: "coding", params: { work_view: "runs" } },
    { area: "operations", params: { tab: "approvalDetail" } }, { area: "admin", params: { tab: "branding" } },
    { area: "knowledge", params: { tab: "users" } }, { area: "chat", params: { session_id: "s1" } },
  ];
  for (const over of targets) {
    const finder = createPageFinder([contribution([page(over)])]);
    assert.deepEqual(finder.rejected, ["sample.runs"], JSON.stringify(over));
    assert.deepEqual(ids(finder, { isAdmin: true, canManageWork: true }), []);
  }
});

test("malformed entries are dropped and the others stay", () => {
  const { keywords: _keywords, ...withoutKeywords } = page();
  const malformed = [
    null, "page", [], withoutKeywords, page({ id: "bad id" }), page({ id: 7 }), page({ label: "Sample" }),
    page({ label: { en: "Sample" } }), page({ label: { en: "Sample", de: "" } }), page({ label: { en: " Sample", de: "Beispiel" } }),
    page({ label: { en: "Sample\nrow", de: "Beispiel" } }), page({ label: { en: "x".repeat(81), de: "Beispiel" } }),
    page({ keywords: { en: "sample", de: [] } }), page({ keywords: { en: new Array(1), de: [] } }),
    page({ keywords: { en: Array(21).fill("sample"), de: [] } }),
    page({ href: "https://example.test" }), page({ requires: [] }), page({ run: () => {} }),
  ];
  for (const entry of malformed) {
    const finder = createPageFinder([contribution([entry, page({ id: "good" })])]);
    assert.equal(finder.rejected.length, 1);
    assert.deepEqual(ids(finder), ["good"]);
  }
});

test("malformed contributions are dropped whole", () => {
  const malformed = [undefined, null, [], contribution([], { id: "" }), contribution(undefined, { version: 2 }),
    contribution(undefined, { slot: "workspace.home" }), contribution({}), contribution(undefined, { admin: true })];
  for (const entry of malformed) {
    const finder = createPageFinder([entry, contribution([page({ id: "good" })], { id: "good.navigation" })]);
    assert.equal(finder.rejected.length, 1);
    assert.deepEqual(ids(finder), ["good"]);
  }
});

test("no entry with a shared id wins, not even over an invalid one", () => {
  const pages = createPageFinder([
    contribution([page({ id: "same" }), page({ id: "good" })], { id: "first" }),
    contribution([page({ id: "same", area: "unknown" })], { id: "second" }),
  ]);
  assert.deepEqual(pages.rejected, ["same"]);
  assert.deepEqual(ids(pages), ["good"]);
  const contributions = createPageFinder([contribution([page({ id: "a" })]), contribution([page({ id: "b" })])]);
  assert.deepEqual(contributions.rejected, ["sample.navigation"]);
  assert.deepEqual(ids(contributions), []);
});

test("later changes to a contribution or a match never reach the finder", () => {
  const source = page();
  const finder = createPageFinder([contribution([source])]);
  source.params.work_view = "intake";
  source.label.en = "Changed";
  finder.find(input())[0].params.work_view = "intake";
  assert.deepEqual(finder.find(input())[0], {
    id: "sample.runs", label: "Sample runs", area: "work", params: { work_view: "runs" },
  });
});

test("rights and the workspace are read strictly", () => {
  const finder = createPageFinder([contribution([
    page(), page({ id: "admin", area: "admin", params: { tab: "users" } }),
    page({ id: "manager", params: { work_view: "intake" } }),
  ])]);
  assert.deepEqual(ids(finder), ["sample.runs"]);
  assert.deepEqual(ids(finder, { isAdmin: "true", canManageWork: 1 }), ["sample.runs"]);
  assert.deepEqual(ids(finder, { canReadWork: undefined }), []);
  for (const workspaceId of [null, undefined, "", "  "]) assert.deepEqual(ids(finder, { workspaceId }), []);
  assert.deepEqual(ids(finder, { isAdmin: true, canManageWork: true }), ["sample.runs", "admin", "manager"]);
});

test("the hook follows language, role, workspace and query, and finds nothing without its host", () => {
  let matches;
  const Probe = (props) => { matches = usePageFinder(props); return null; };
  const finder = createPageFinder([contribution()]);
  const element = (over, value = finder) =>
    createElement(PageFinderContext.Provider, { value }, createElement(Probe, input(over)));
  let view;
  act(() => { view = TestRenderer.create(element()); });
  const show = (...args) => { act(() => view.update(element(...args))); return matches.map((match) => match.label); };
  const first = matches;
  assert.deepEqual(show(), ["Sample runs"]);
  assert.equal(matches, first, "an unchanged input keeps the same result");
  assert.deepEqual(show({ locale: "de" }), ["Beispielläufe"]);
  assert.deepEqual(show({ canReadWork: false }), []);
  assert.deepEqual(show({ workspaceId: null }), []);
  assert.deepEqual(show({ query: "" }), []);
  assert.deepEqual(show({}, null), []);
  const sources = createPageFinder([contribution([page({ area: "knowledge", params: { tab: "workspaceKnowledge" } })])]);
  assert.deepEqual(show({}, sources), []);
  assert.deepEqual(show({ workspaceAdmin: "active" }, sources), ["Sample runs"]);
  assert.deepEqual(show({ workspaceAdmin: "none" }, sources), [], "a lost right takes the page away");
  act(() => view.unmount());
});
