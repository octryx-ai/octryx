// Run: node --import ./tests/unit/register-ts.mjs --test tests/unit/threadStatus.test.mjs
// Chat status in the sidebar: what each row reports, the status filter with its counts, paging, bulk actions, language.
import assert from "node:assert/strict";
import fs from "node:fs";
import { afterEach, test } from "node:test";
import { createElement } from "react";

import * as localeStore from "../../src/i18n/localeStore.ts";
import { bulkResultMessage } from "../../src/chat/threadBulkActions.ts";
import { threadGroupBulk } from "../../src/chat/threadGroupBulk.ts";
import { EMPTY_THREAD_SELECTION, selectThreads } from "../../src/chat/threadSelection.ts";
import {
  countThreadStatuses, filterGroupsByStatus, nestedStatusText, threadStatusGroups, threadStatusKind,
} from "../../src/chat/threadStatus.ts";
import { threadRowTime } from "../../src/chat/threadTime.ts";
import { act, load, noop, render, text } from "./renderGuardHarness.mjs";

const t = (id, extra = {}) => ({
  id, title: `Chat ${id}`, preview: "", messageCount: 0, projectName: "", runtimeLabel: "", isSelected: false,
  status: "active", startedAt: "2026-01-05T09:00:00Z", ...extra,
});
const RUNNING = { runStatus: "in_progress" };
const APPROVAL = { runStatus: "awaiting_approval" };
const FAILED = { runStatus: "failed" };
const DONE = { runStatus: "completed" };
const group = (sessions, extra = {}) => ({ projectId: "p1", projectName: "Alpha", sessions, totalThreadCount: sessions.length, ...extra });
const byClass = (root, name) => root.findAll((node) => typeof node.type === "string"
  && String(node.props.className ?? "").split(" ").includes(name));

afterEach(() => act(() => localeStore.setLocale("en")));

test("approval, an open question and a run are told apart", () => {
  assert.equal(threadStatusKind(t("1", APPROVAL)), "approval");
  assert.equal(threadStatusKind(t("1", { status: "pending_approval" })), "approval");
  assert.equal(threadStatusKind(t("1", { runCompletionReason: "human_input_required" })), "attention");
  assert.equal(threadStatusKind(t("1", { ...APPROVAL, runCompletionReason: "human_input_required" })), "approval");
  assert.equal(threadStatusKind(t("1", RUNNING)), "running");
});

test("a chat waiting for its agents stays in the running group", () => {
  for (const runStatus of ["awaiting_subagents", "waiting_children"]) {
    const thread = t("1", { runStatus });
    assert.equal(threadStatusKind(thread), "helpers");
    assert.deepEqual(threadStatusGroups(thread), ["running"]);
  }
});

test("a missing or unknown status is idle, never done; a reported end is kept", () => {
  for (const extra of [{}, { status: undefined }, { status: null, runStatus: null }, { status: "something_new" }]) {
    assert.equal(threadStatusKind(t("1", extra)), "idle");
  }
  assert.equal(threadStatusKind(t("1", DONE)), "done");
  assert.equal(threadStatusKind(t("1", { status: "completed" })), "done");
  assert.equal(threadStatusKind(t("1", { status: "failed" })), "error");
  assert.equal(threadStatusKind(t("1", { status: "cancelled" })), "stopped");
});

test("a waiting sub-chat counts for its parent and is named on the folded line", () => {
  const parent = t("1", { ...DONE, subThreads: [t("2", APPROVAL), t("3", APPROVAL), t("4", FAILED), t("5")] });
  assert.deepEqual(threadStatusGroups(parent), ["approval", "problem"]);
  assert.equal(nestedStatusText(parent.subThreads, "en"), "Needs approval (2) · Failed (1)");
  assert.equal(nestedStatusText([t("5")], "en"), "");
});

test("counts and filter cover the loaded chats; a group with unloaded chats stays reachable", () => {
  const groups = [group([t("1", RUNNING), t("2", FAILED), t("3", { latestTurnStopped: true }), t("4", DONE)]),
    group([t("5")], { projectId: "p2", hasMore: true, totalThreadCount: 30 }), group([t("6")], { projectId: "p3" })];
  assert.deepEqual(countThreadStatuses(groups), { all: 6, approval: 0, attention: 0, running: 1, problem: 2, idle: 3 });
  assert.equal(filterGroupsByStatus(groups, "all"), groups);
  const problems = filterGroupsByStatus(groups, "problem");
  assert.deepEqual(problems.map((item) => [item.projectId, item.sessions.map((row) => row.id)]), [["p1", ["2", "3"]], ["p2", []]]);
  assert.equal(problems[1].statusFilter.source, groups[1]);
});

const windowStub = { addEventListener: noop, removeEventListener: noop, setTimeout, clearTimeout,
  localStorage: { getItem: () => null, setItem: noop } };
const { SidebarShell } = load("chat/SidebarShell.tsx", {
  localeStore,
  ThreadArchivedView: { ThreadArchivedView: () => null },
  ThreadBulkControls: { ThreadBulkActionBar: () => null, ThreadBulkHeader: () => null, ThreadBulkOverlays: () => null },
}, { window: windowStub });

function bulkStub(extra = {}) {
  return { bulkMode: false, selection: EMPTY_THREAD_SELECTION, query: "", searchOffers: {}, enter: noop, archiveOne: noop,
    deleteOne: noop, selectAll: noop, restore: noop, toggle: noop, groupCheck: noop, clearScope: noop, selectScope: noop, ...extra };
}
const shellProps = (groups, extra = {}) => ({
  chatState: { projects: [{ id: "p1", name: "Alpha" }], archivedThreadCount: 0, selectedSession: { id: "x" },
    selectedProjectId: "", currentUser: { id: "u1" } },
  filteredThreadGroups: groups, handleThreadSelect: noop, handleNewThread: async () => {}, threadSearchQuery: "",
  setThreadSearchQuery: noop, threadBulk: bulkStub(), onPinThread: noop, onRenameThread: noop, onArchiveThread: noop,
  onExportThread: noop, onExportAnalysisThread: noop, onDeleteThread: noop, onLoadThreadGroupPage: noop,
  collapsed: false, onToggleCollapsed: noop, ...extra,
});
const chip = (view, value) => view.root.findAll((node) => node.type === "button"
  && node.props["data-testid"] === `thread-status-filter-${value}`)[0];
const press = (view, value) => act(async () => chip(view, value).props.onClick());
const titles = (view) => byClass(view.root, "thread-card__title-text").map(text);
const update = (view, props) => act(async () => view.update(createElement(SidebarShell, props)));

test("the filter shows only the groups that occur, narrows the rows and toggles back", async () => {
  const view = await render(SidebarShell, shellProps([group([t("1", RUNNING), t("2", APPROVAL), t("3")])]));
  assert.deepEqual(byClass(view.root, "thread-status-filter__option").map(text), ["All 3", "Approval 1", "Running 1", "Idle 1"]);
  assert.equal(chip(view, "all").props["aria-pressed"], true);
  await press(view, "approval");
  assert.equal(chip(view, "approval").props["aria-pressed"], true);
  assert.deepEqual(titles(view), ["Chat 2"]);
  assert.equal(text(byClass(view.root, "thread-group__title-meta")[0]), "1 of 3");
  assert.equal(text(byClass(view.root, "sidebar__section-meta")[0]), "3 chats · 1 Workspace");
  await press(view, "approval");
  assert.equal(chip(view, "all").props["aria-pressed"], true);
  act(() => view.unmount());
});

test("a refreshed status moves the row out of the active filter and says that none is left", async () => {
  const view = await render(SidebarShell, shellProps([group([t("1", RUNNING), t("2")])]));
  await press(view, "running");
  assert.deepEqual(titles(view), ["Chat 1"]);
  await update(view, shellProps([group([t("1", DONE), t("2")])]));
  assert.deepEqual(titles(view), []);
  assert.equal(text(chip(view, "running")), "Running 0");
  assert.equal(text(byClass(view.root, "sidebar__empty")[0]), "No loaded chat matches the status “Running”.");
  await update(view, shellProps([group([t("1", DONE), t("2", RUNNING)])]));
  assert.deepEqual(titles(view), ["Chat 2"]);
  act(() => view.unmount());
});

test("every row names its status, not by colour alone; quiet rows stay compact", async () => {
  const view = await render(SidebarShell, shellProps([group([t("1", FAILED), t("2")])], { threadSearchQuery: "chat" }));
  const markers = byClass(view.root, "thread-status").map((node) => [node.props.role, node.props["aria-label"]]);
  assert.deepEqual(markers, [["img", "Failed"], ["img", "Idle"]]);
  const paths = byClass(view.root, "thread-status").map((node) => node.findByType("path").props.d);
  assert.notEqual(paths[0], paths[1]);
  assert.deepEqual(byClass(view.root, "thread-card__state").map(text), ["Failed"]);
  act(() => view.unmount());
});

test("under a filter Load more asks for the next page of the whole group, also during a search", async () => {
  const source = group([t("1", RUNNING), t("2")], { hasMore: true, totalThreadCount: 30, nextOffset: 2, pageSize: 20 });
  const loaded = [];
  const view = await render(SidebarShell, shellProps([source],
    { threadSearchQuery: "chat", onLoadThreadGroupPage: (item) => { loaded.push(item); } }));
  assert.equal(text(byClass(view.root, "thread-status-filter__note")[0]), "Counts cover the 2 loaded of 30 chats");
  await press(view, "running");
  const more = byClass(view.root, "thread-group__load-more")[0];
  assert.equal(text(more), "Load 20 more · 28 not loaded");
  await act(async () => more.props.onClick());
  assert.equal(loaded[0], source);
  act(() => view.unmount());
});

test("a filter opens the parent of a matching sub-chat", async () => {
  const parent = t("1", { subThreads: [t("2", APPROVAL)] });
  const view = await render(SidebarShell, shellProps([group([parent])], { threadSearchQuery: "Chat 1" }));
  assert.equal(text(view.root.findByProps({ "data-testid": "thread-subchats-folded" })), "1 subchat · Needs approval (1)");
  await press(view, "approval");
  assert.deepEqual(titles(view), ["Chat 1", "Chat 2"]);
  act(() => view.unmount());
});

test("bulk mode acts on the shown rows only and drops a server scope when the filter changes", async () => {
  const cleared = [];
  const checked = [];
  const scope = { projectId: "p1", query: "", asOf: "2026-01-05T09:00:00Z", exceptIds: [], count: 30 };
  const threadBulk = bulkStub({ bulkMode: true, selection: { ids: {}, scopes: { p1: scope } },
    clearScope: (id) => cleared.push(id), groupCheck: (id, visible) => checked.push([id, ...visible]) });
  const groups = [group([t("1", FAILED), t("2")], { hasMore: true, totalThreadCount: 30 })];
  const view = await render(SidebarShell, shellProps(groups, { threadBulk }));
  await press(view, "problem");
  assert.deepEqual(cleared, ["p1"]);
  const groupBox = view.root.find((node) => node.type === "input" && /Alpha/.test(node.props["aria-label"] ?? ""));
  await act(async () => groupBox.props.onChange());
  assert.deepEqual(checked, [["p1", "1"]]);
  act(() => view.unmount());
});

test("no Select all offer under a status filter; the shown rows stay selectable", () => {
  const source = group([t("1", FAILED), t("2")], { hasMore: true, totalThreadCount: 30 });
  const toggled = [];
  const selection = selectThreads(EMPTY_THREAD_SELECTION, [{ id: "1", projectId: "p1" }, { id: "2", projectId: "p1" }]);
  const threadBulk = bulkStub({ bulkMode: true, selection, toggle: (ref) => toggled.push(ref) });
  assert.equal(threadGroupBulk(threadBulk, source, []).banner.kind, "offer");
  const [filtered] = filterGroupsByStatus([source], "problem");
  const bulk = threadGroupBulk(threadBulk, filtered, []);
  assert.equal(bulk.banner, null);
  assert.equal(bulk.checkState, "visible");
  bulk.onToggleRow(filtered.sessions[0], false);
  assert.deepEqual(toggled, [{ id: "1", projectId: "p1" }]);
});

test("a language change updates the open list; titles and Workspace names stay as they are", async () => {
  const view = await render(SidebarShell, shellProps([group([t("1", APPROVAL), t("2", RUNNING)])], { threadSearchQuery: "chat" }));
  await act(async () => localeStore.setLocale("de"));
  assert.deepEqual(byClass(view.root, "thread-status-filter__option").map(text), ["Alle 2", "Freigabe 1", "Läuft 1"]);
  assert.deepEqual(byClass(view.root, "thread-card__state").map(text).sort(), ["Freigabe nötig", "Läuft"]);
  assert.equal(view.root.findByType("input").props["aria-label"], "Alle Chats durchsuchen");
  assert.equal(view.root.findAllByProps({ "aria-label": "Aktionen für Chat 1" }).length, 1);
  assert.deepEqual(titles(view).sort(), ["Chat 1", "Chat 2"]);
  assert.equal(text(byClass(view.root, "thread-group__title-name")[0]), "Alpha");
  await act(async () => localeStore.setLocale("en"));
  assert.deepEqual(byClass(view.root, "thread-status-filter__option").map(text), ["All 2", "Approval 1", "Running 1"]);
  act(() => view.unmount());
});

test("results and times read in German too", () => {
  const result = { affectedIds: ["1"], skipped: [{ id: "2", reason: "running" }], running: 1, subChats: 0, byProject: [] };
  assert.equal(bulkResultMessage("archive", result, "de"), "1 Chat archiviert · 1 übersprungen: läuft noch.");
  const now = new Date(2026, 9, 8, 15, 40);
  assert.match(threadRowTime(new Date(2026, 9, 7, 14, 5).toISOString(), now, "de").label, /^Mi\.? 14:05$/);
});

test("the status styles use tokens, respect reduced motion and give touch-sized filters", () => {
  const css = fs.readFileSync(new URL("../../src/styles/chat/thread-status.css", import.meta.url), "utf8");
  assert.doesNotMatch(css, /#[0-9a-f]{3,8}\b|rgba?\(/i);
  assert.match(css, /prefers-reduced-motion: reduce/);
  assert.match(css, /pointer: coarse[\s\S]*min-height: var\(--ds-control-touch\)/);
});
