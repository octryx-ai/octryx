// My work asks who the person is only when the server would accept one of the offered people; connections are optional.
import assert from "node:assert/strict";
import { createRequire } from "node:module";
import { test } from "node:test";
import { fileURLToPath } from "node:url";
import fs from "node:fs";
import path from "node:path";
import vm from "node:vm";
import { createElement } from "react";
import TestRenderer from "react-test-renderer";
import { loadMyWork } from "../../src/chat/work/myWork/myWorkApi.ts";
import { myWorkMessage, myWorkStateFrom } from "../../src/chat/work/myWork/myWorkModel.ts";

const require = createRequire(import.meta.url);
const ts = require("typescript");
const { act } = TestRenderer;
globalThis.IS_REACT_ACT_ENVIRONMENT = true;
const SRC = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../../src");
const text = (node) => (typeof node === "string" ? node : (node.children || []).map(text).join(""));

// What the server says is installed; a test that is about something else has Jira.
const JIRA = { status: "ready", native: [{ key: "jira", label: "Jira", knowledge: true, tools: 1 }], retry() {} };
let installed = JIRA;

function loadFile(file) {
  const { outputText } = ts.transpileModule(fs.readFileSync(file, "utf8"), {
    compilerOptions: { module: ts.ModuleKind.CommonJS, jsx: ts.JsxEmit.ReactJSX, esModuleInterop: true },
  });
  const module = { exports: {} };
  vm.runInNewContext(outputText, {
    module, exports: module.exports, console, setTimeout, clearTimeout,
    require: (name) => {
      if (name.endsWith(".css")) return {};
      if (!name.startsWith(".")) return require(name);
      if (name.endsWith("/installedConnectors")) return { useInstalledConnectors: () => installed };
      const base = path.resolve(path.dirname(file), name);
      return loadFile(fs.existsSync(`${base}.tsx`) ? `${base}.tsx` : `${base}.ts`);
    },
  });
  return module.exports;
}
const { WorkMyWorkPanel } = loadFile(path.join(SRC, "chat/work/myWork/WorkMyWork.tsx"));

function render(state, items, overrides = {}) {
  const myWork = { state, scope: "mine", setScope: () => {}, changing: false, setChanging: () => {}, busy: false,
    choose: async () => {}, clear: async () => {}, retry: () => {}, ...overrides };
  let view;
  act(() => { view = TestRenderer.create(createElement(WorkMyWorkPanel, { myWork, items })); });
  return view.root;
}
const button = (root, label) => root.findAll((node) => node.type === "button" && text(node) === label)[0];
const set = { kind: "set", identity: { accountId: "acc-alex", displayName: "Alex" } };

const jira = { id: "wi-1", source_type: "jira", assignee: "acc-alex", assignee_display: "Alex" };
const native = { id: "wi-2", source_type: "platform", assignee: "user-1", assignee_display: "Sam" };
const withoutOptions = [[{ kind: "unset" }], [{ kind: "unavailable" }], [set, { changing: true }]];

function assertNoIdentityPrompt(root) {
  assert.match(text(root), /connecting an external system is optional/i);
  assert.doesNotMatch(text(root), /Jira|ServiceNow/);
  assert.equal(root.findAllByType("select").length, 0);
  assert.ok(button(root, "Show all items"));
}

test("no work items: says the Workspace is empty, not that assignments or an identity are missing", () => {
  for (const [state, overrides] of withoutOptions) {
    const root = render(state, [], overrides);
    assert.match(text(root), /No work items yet/);
    assert.doesNotMatch(text(root), /assigned|not available/);
    assertNoIdentityPrompt(root);
  }
});

test("work items without assignees: says assignments are missing", () => {
  for (const [state, overrides] of withoutOptions) {
    const root = render(state, [{ ...jira, assignee: null }, { ...native, assignee: " " }], overrides);
    assert.match(text(root), /No assigned work items yet/);
    assertNoIdentityPrompt(root);
  }
});

test("assigned items without a selectable identity: says so instead of calling the work empty", () => {
  for (const [state, overrides] of [[{ kind: "unset" }], [set, { changing: true }]]) {
    const root = render(state, [native], overrides);
    assert.match(text(root), /No identity to choose/);
    assert.doesNotMatch(text(root), /No (assigned )?work items yet/);
    assertNoIdentityPrompt(root);
  }
  assert.match(text(render({ kind: "unavailable" }, [native])), /needs configuration/);
});

test("the picker offers only people the server accepts as an identity", () => {
  const root = render({ kind: "unset" }, [jira, native]);
  assert.deepEqual(root.findAllByType("option").map(text), ["Choose a person", "Alex"]);
});

test("items of a connector that is not installed offer nobody to choose, and a saved choice can still be forgotten", () => {
  try {
    installed = { ...JIRA, native: [] };
    for (const [state, overrides] of [[{ kind: "unset" }], [set, { changing: true }]]) {
      const root = render(state, [jira], overrides);
      assert.match(text(root), /No identity to choose/);
      assertNoIdentityPrompt(root);
      assert.equal(Boolean(button(root, "Forget my choice")), state === set);
    }
    installed = { ...JIRA, status: "unavailable", native: [] };
    const failed = render({ kind: "unset" }, [jira]);
    assertNoIdentityPrompt(failed);
    assert.ok(button(failed, "Try again"));
    installed = { ...JIRA, status: "loading", native: [] };
    const loading = render({ kind: "unset" }, [jira]);
    assert.doesNotMatch(text(loading), /Jira/);
    assert.equal(loading.findAllByType("select").length, 0);
  } finally {
    installed = JIRA;
  }
});

test("messages about the choice itself name no vendor", async () => {
  assert.doesNotMatch(myWorkMessage({ kind: "loading" }) + myWorkMessage({ kind: "unavailable" }), /Jira/);
  assert.doesNotMatch(myWorkStateFrom(500, null).message, /Jira/);
  const previous = globalThis.fetch;
  globalThis.fetch = async () => { throw new Error("offline"); };
  try {
    assert.doesNotMatch((await loadMyWork("ws-1")).message, /Jira/);
  } finally {
    globalThis.fetch = previous;
  }
});

test("no assignees: a saved choice can still be kept or forgotten", () => {
  const calls = [];
  const root = render(set, [], { changing: true, setChanging: (value) => calls.push(value), clear: async () => { calls.push("clear"); } });
  act(() => button(root, "Cancel").props.onClick());
  act(() => button(root, "Forget my choice").props.onClick());
  assert.deepEqual(calls, [false, "clear"]);
});

test("a load error stays visible and assignees still offer the choice", () => {
  const failed = render({ kind: "error", message: "Database busy" }, []);
  assert.match(text(failed), /Database busy/);
  assert.ok(button(failed, "Try again"));
  const root = render({ kind: "unset" }, [jira]);
  assert.match(text(root), /Who are you in Jira\?/);
  assert.equal(root.findAllByType("select").length, 1);
});
