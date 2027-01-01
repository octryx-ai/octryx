// Run: node --import ./tests/unit/register-ts.mjs --test tests/unit/workLocalization.test.mjs
//
// The Work area follows the chosen language while it is on screen; the team's own data keeps its wording.
import assert from "node:assert/strict";
import { test } from "node:test";
import { createElement } from "react";
import { act, button, byTestId, item, render, text, workModules } from "./workLocaleSupport.mjs";

const noop = () => {};

test("the board switches language in place: columns, badges and controls, never titles, keys or names", () => {
  const { load, speak } = workModules();
  const { WorkBoard } = load("chat/work/WorkAreaViews.tsx");
  const items = [item({ sync_state: "conflict", assignee: null, assignee_display: null }), item({ id: "wi-2", source_key: "BRD-2" })];
  const view = render(createElement(WorkBoard, { items, hasIntakes: true, onOpenItem: noop }));
  assert.match(text(view.root), /Development.*Sync conflict.*Unassigned/);
  speak("de");
  const german = text(view.root);
  assert.match(german, /Entwicklung.*Synchronisierungskonflikt.*Nicht zugewiesen/);
  assert.match(german, /13 leere Spalten ausgeblendet\./);
  assert.match(german, /BRD-2Login fixJane Doe/);
  assert.doesNotMatch(german, /Development|Unassigned|Show all columns/);
  speak("en");
  assert.match(text(view.root), /13 empty columns hidden\./);
  act(() => view.unmount());
});

test("a label a workflow gives its state, and a state nobody lists, are not translated", () => {
  const { load, speak } = workModules();
  const { WorkBoard } = load("chat/work/WorkAreaViews.tsx");
  const workflows = [{ key: "w", is_active: true, is_default: true, states: [{ key: "development", label: "Building" }] }];
  const items = [item(), item({ id: "wi-2", work_state: "lab_check" })];
  speak("de");
  const view = render(createElement(WorkBoard, { items, hasIntakes: true, onOpenItem: noop, workflows }));
  const headers = view.root.findAllByType("header").map(text);
  assert.deepEqual(headers, ["Building1", "Lab check1"]);
  act(() => view.unmount());
});

test("the table switches its headers, states and Done line", () => {
  const { load, speak } = workModules();
  const { WorkTable } = load("chat/work/WorkAreaViews.tsx");
  const items = [item(), item({ id: "wi-2", source_key: "BRD-2", work_state: "done" })];
  const view = render(createElement(WorkTable, { items, hasIntakes: true, onOpenItem: noop }));
  assert.match(text(view.root), /1 done item hidden\./);
  speak("de");
  assert.match(text(view.root), /1 erledigter Vorgang ausgeblendet\./);
  const headers = view.root.findAllByType("th").map(text);
  for (const label of ["Vorgang", "Status", "Zugewiesen an", "Handlungsbedarf", "Aktualisiert"]) assert.ok(headers.includes(label), label);
  act(() => button(view.root, "Erledigte anzeigen").props.onClick());
  assert.match(text(view.root), /BRD-2/);
  act(() => view.unmount());
});

test("the menu switches its groups and entries and keeps every entry", () => {
  const { load, speak } = workModules();
  const { WorkAreaNav } = load("chat/work/WorkAreaNav.tsx");
  const view = render(createElement(WorkAreaNav, { host: "work", activeKey: "board", onSelectLocal: noop, onOpenOther: noop }));
  const entries = () => view.root.findAll((node) => node.type === "button").map((node) => node.props["data-entry"]);
  const before = entries();
  assert.match(text(view.root), /Plan.*Work items.*Deliver/);
  speak("de");
  assert.deepEqual(entries(), before);
  assert.match(text(view.root), /Planen.*Vorgänge.*Umsetzen/);
  assert.equal(view.root.findByType("nav").props["aria-label"], "Arbeitsnavigation");
  act(() => view.unmount());
});

test("My work switches its question and its own errors; a server's message stays as sent", () => {
  const jira = { status: "ready", native: [{ key: "jira", label: "Jira", knowledge: true, tools: 1 }], retry: noop };
  const { load, speak } = workModules({}, { "/installedConnectors": { useInstalledConnectors: () => jira } });
  const { WorkMyWorkPanel } = load("chat/work/myWork/WorkMyWork.tsx");
  const { IDENTITY_LOAD_FAILED, myWorkMessage, myWorkStateFrom } = load("chat/work/myWork/myWorkModel.ts");
  const myWork = { state: { kind: "unset" }, scope: "mine", setScope: noop, changing: false, setChanging: noop, busy: false,
    choose: async () => {}, clear: async () => {}, retry: noop };
  const view = render(createElement(WorkMyWorkPanel, { myWork, items: [item()] }));
  speak("de");
  assert.match(text(view.root), /Wer sind Sie in Jira\?/);
  assert.deepEqual(view.root.findAllByType("option").map(text), ["Person auswählen", "Jane Doe"]);
  assert.equal(myWorkMessage({ kind: "error", message: IDENTITY_LOAD_FAILED }, "de"), "Ihre Identität konnte nicht geladen werden.");
  const unknown = myWorkStateFrom(422, { detail: { code: "unknown_jira_account", message: "x" } });
  assert.match(myWorkMessage(unknown, "de"), /^Diese Person hat in diesem Workspace keine Jira-Vorgänge/);
  assert.equal(myWorkMessage({ kind: "error", message: "Database busy" }, "de"), "Database busy");
  act(() => view.unmount());
});

test("the refresh icon has a name in both languages, reports loading and still refreshes", () => {
  const { load, speak } = workModules();
  const { WorkRefreshButton } = load("chat/work/WorkRefreshButton.tsx");
  let refreshed = 0;
  const view = render(createElement(WorkRefreshButton, { loading: true, onRefresh: () => { refreshed += 1; } }));
  const refresh = () => byTestId(view.root, "work-refresh")[0];
  assert.equal(refresh().props["aria-label"], "Refresh");
  assert.equal(refresh().props["aria-busy"], true);
  assert.equal(refresh().findByType("svg").props["aria-hidden"], "true");
  speak("de");
  assert.equal(refresh().props["aria-label"], "Aktualisieren");
  act(() => refresh().props.onClick());
  assert.equal(refreshed, 1);
  act(() => view.unmount());
});
