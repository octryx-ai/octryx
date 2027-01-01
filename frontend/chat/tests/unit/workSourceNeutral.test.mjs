// A work item names a vendor only when its source is that vendor: native and sourceless items stay neutral.
import assert from "node:assert/strict";
import fs from "node:fs";
import { createRequire } from "node:module";
import path from "node:path";
import { test } from "node:test";
import { fileURLToPath } from "node:url";
import vm from "node:vm";
import { createElement } from "react";
import TestRenderer from "react-test-renderer";
import { closeResultText, closeWhereText } from "../../src/chat/work/workItemClose.ts";
import { workItemDetailStatus, workItemExceptions } from "../../src/chat/work/workItemExceptions.ts";
import { sourceEffectText, transitionPlan, transitionResultText } from "../../src/chat/work/workTransitionModel.ts";
import { itemsInScope, openingScope } from "../../src/chat/work/myWork/myWorkModel.ts";
import { EMPTY_WORK_FILTERS } from "../../src/chat/work/workUtils.ts";

const require = createRequire(import.meta.url);
const ts = require("typescript");
const { act } = TestRenderer;
globalThis.IS_REACT_ACT_ENVIRONMENT = true;
const SRC = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../../src");
const VENDOR = /Jira|ServiceNow/;
const text = (node) => (typeof node === "string" ? node : (node.children || []).map(text).join(""));

function loadFile(file) {
  const { outputText } = ts.transpileModule(fs.readFileSync(file, "utf8"), {
    compilerOptions: { module: ts.ModuleKind.CommonJS, jsx: ts.JsxEmit.ReactJSX, esModuleInterop: true },
  });
  const module = { exports: {} };
  vm.runInNewContext(outputText, {
    module, exports: module.exports, console, setTimeout, clearTimeout, URL, Intl, Date,
    require: (name) => {
      if (name.endsWith(".css")) return {};
      if (!name.startsWith(".")) return require(name);
      const base = path.resolve(path.dirname(file), name);
      return loadFile(fs.existsSync(`${base}.tsx`) ? `${base}.tsx` : `${base}.ts`);
    },
  });
  return module.exports;
}
function render(relative, name, props) {
  const Component = loadFile(path.join(SRC, relative))[name];
  let view;
  act(() => { view = TestRenderer.create(createElement(Component, props)); });
  return view.root;
}

const item = (source_type, extra = {}) => ({
  id: "wi-1", project_id: "ws-1", source_type, source_instance: "", source_key: "OCX-1", title: "Fix login",
  description: "Users cannot log in.", work_state: "development", sync_state: "platform_native", assignee: "user-1",
  assignee_display: "Sam", ...extra,
});
const NEUTRAL = [["platform"], [""], [null], [undefined]].map(([source]) => item(source));

test("close, status and exception texts of native and sourceless items name no vendor", () => {
  for (const entry of NEUTRAL) {
    const texts = [
      closeWhereText(entry), closeWhereText({ ...entry, close_mode: "local_only" }),
      closeResultText(entry, { closed: true, mode: "local_only" }), workItemDetailStatus(entry),
      ...workItemExceptions({ ...entry, sync_state: "removed_from_source_filter" }).map((exception) => exception.label),
    ];
    assert.doesNotMatch(texts.join("\n"), VENDOR);
  }
  assert.equal(closeWhereText(item("platform")), "Closes OCX-1.");
  assert.equal(closeResultText(item("platform"), { closed: true, mode: "local_only" }), "OCX-1 closed.");
});

test("transition texts follow the item's source", () => {
  const preview = { source_sync_preview: { will_mutate_source: false, effects: [] }, conflict: {} };
  const event = { dry_run: false, source_sync_preview: {}, conflict: {} };
  for (const entry of NEUTRAL) {
    assert.doesNotMatch(transitionPlan(entry, null, preview).localReason, VENDOR);
    assert.doesNotMatch(transitionResultText("Review", preview, entry.source_type), VENDOR);
    assert.doesNotMatch(sourceEffectText(event, entry.source_type), VENDOR);
  }
  assert.equal(sourceEffectText(event, "jira"), "Jira: nothing written.");
  assert.equal(transitionResultText("Review", preview, "jira"), "Moved to Review. Nothing was written to Jira.");
});

test("the detail shows a native or sourceless item without a vendor; Jira and ServiceNow keep their own view", () => {
  const view = (entry, part) => text(render("chat/work/WorkItemSource.tsx", "WorkItemSource",
    { item: entry, projects: [], acceptanceCriteria: "Login works", part }));
  for (const entry of NEUTRAL) {
    assert.match(view(entry, "request"), /Users cannot log in\..*Login works/);
    assert.match(view(entry, "fields"), /Sam/);
    assert.doesNotMatch(view(entry, "request") + view(entry, "fields"), VENDOR);
  }
  assert.match(view(item("jira"), "fields"), /Jira Source/);
  assert.match(view(item("servicenow"), "fields"), /ServiceNow Source/);
});

test("the filter bar names no vendor of its own, and offers the sources that are there", () => {
  const options = { sourceTypes: ["jira", "platform", "unknown"], sourceProjects: [], sourceStatuses: [], workStates: [], syncStates: [],
    assignees: [], labels: [], fixVersions: [], sprints: [] };
  const root = render("chat/work/WorkFilters.tsx", "WorkFiltersBar", { filters: EMPTY_WORK_FILTERS, setFilters: () => {}, options,
    projects: [], assigneeLabels: {}, workflows: [] });
  assert.equal(text(root).match(/Jira/g).length, 1, "only the Jira source option");
  const source = root.findAll((node) => node.type === "select" && node.props["aria-label"] === "Source")[0];
  assert.deepEqual(source.findAllByType("option").map(text), ["Source", "Jira", "Platform", "Unknown source"]);
  assert.ok(root.findAll((node) => node.type === "select" && node.props["aria-label"] === "Source project").length);
});

test("Work opens on all items while nobody could be chosen; a saved identity or choice always wins", () => {
  const native = [item("platform")];
  const jira = [item("jira", { assignee: "acc-1" })];
  const unset = { kind: "unset" };
  const set = { kind: "set", identity: { accountId: "acc-1", displayName: "Alex" } };
  assert.equal(openingScope("mine", false, unset, native), "all");
  assert.equal(openingScope("mine", false, unset, []), "all");
  assert.equal(openingScope("mine", false, unset, jira), "mine", "the choice is offered where it can be made");
  assert.equal(openingScope("mine", true, unset, native), "mine", "the person asked for My work");
  assert.equal(openingScope("mine", false, set, native), "mine");
  assert.equal(openingScope("all", true, set, jira), "all");
  assert.deepEqual(itemsInScope(jira, "mine", set), jira);
});

test("a native-only Workspace opens on its items; asking for My work and Show all items both take effect", async () => {
  const previous = { fetch: globalThis.fetch, window: globalThis.window };
  const stored = {};
  const window = { location: { search: "", pathname: "/chat" }, addEventListener() {}, removeEventListener() {},
    history: { replaceState() {} }, localStorage: { getItem: (key) => stored[key] ?? null, setItem: (key, value) => { stored[key] = value; } } };
  Object.assign(globalThis, { window, fetch: async () => ({ ok: true, status: 200, json: async () => ({ account_id: null }) }) });
  let view;
  try {
    const { useWorkAreaItems } = await import("../../src/chat/work/useWorkAreaState.ts");
    const items = [item("platform")];
    let current;
    function Probe() {
      current = useWorkAreaItems("ws-1", { items, loading: false, error: null },
        { filters: EMPTY_WORK_FILTERS, reloadToken: 0, activeNav: "board", handleEmptyAction: () => {} });
      return null;
    }
    await act(async () => { view = TestRenderer.create(createElement(Probe)); });
    assert.deepEqual([current.myWork.scope, current.askMyWork, current.filteredItems.length], ["all", false, 1]);
    await act(async () => current.myWork.setScope("mine"));
    assert.deepEqual([current.myWork.scope, current.askMyWork], ["mine", true]);
    await act(async () => current.onEmptyAction("showAllItems"));
    assert.deepEqual([current.myWork.scope, current.filteredItems.length], ["all", 1]);
  } finally {
    if (view) act(() => view.unmount());
    Object.assign(globalThis, previous);
  }
});
