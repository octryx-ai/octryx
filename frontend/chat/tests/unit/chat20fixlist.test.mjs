// Run: node --import ./tests/unit/register-ts.mjs --test tests/unit/chat20fixlist.test.mjs
// Chat list: a late answer never moves the user, list refreshes keep the open chat, archived paging, folding, bulk count.
import assert from "node:assert/strict";
import { test } from "node:test";
import { createElement } from "react";

import { applyLoadedChatState } from "../../src/chat/chatBootstrapApply.ts";
import { performThreadBulkAction, restoreThreads } from "../../src/chat/threadBulkActions.ts";
import { EMPTY_THREAD_SELECTION, selectGroupScope, toggleThread } from "../../src/chat/threadSelection.ts";
import { useThreadSidebarActions } from "../../src/chat/useThreadSidebarActions.ts";
import { loadStubbed } from "./adminGuardStubLoader.mjs";
import { act, flush, load, noop, render, text } from "./renderGuardHarness.mjs";

const OPEN_A = "?session_id=a";
const OPEN_B = "?session_id=b";
const NEW = "?new=true&project_id=p1";

function browser(search) {
  const go = (_state, _title, url) => { window.location.search = new URL(url, "http://x").search; };
  const window = {
    location: { search }, history: { replaceState: go, pushState: go },
    localStorage: { getItem: () => null, setItem: noop, removeItem: noop },
  };
  return window;
}

// Records what follows a request; `during` is the address the user moves to while the request is open.
function setup({ search = OPEN_A, during, fails = false } = {}) {
  const window = browser(search);
  globalThis.window = window;
  const log = [];
  const answer = (payload) => async () => {
    if (during !== undefined) window.location.search = during;
    if (fails) throw new Error("Offline");
    return payload;
  };
  return {
    window, log, answer,
    loadState: async (target, options) => { log.push(`${options?.silent ? "silent" : "load"} ${target}`); },
    refreshThreadList: () => { log.push("list"); },
  };
}

const ACTIONS = {
  "bulk archive": (env, id) => performThreadBulkAction({
    readJson: env.answer({ affected_ids: [id] }), loadState: env.loadState, refreshThreadList: env.refreshThreadList,
    selection: toggleThread(EMPTY_THREAD_SELECTION, { id, projectId: "p1" }), action: "archive",
    selectedSessionId: "a", newThreadSearch: NEW,
  }),
  "row delete": (env, id) => sidebar(env).handleDeleteThread({ id }),
  "header archive": (env, id) => sessionModule(env).archiveThread(sessionArgs(env), id,
    () => sessionModule(env).archiveSelectedSession(sessionArgs(env))),
};

const sidebar = (env) => useThreadSidebarActions({
  selectedSessionId: "a", selectedProjectId: "p1", selectedRuntimeTargetId: "", canDeleteThreads: true,
  readJson: env.answer({ ok: true }), loadState: env.loadState, refreshThreadList: env.refreshThreadList,
});
const sessionModule = (env) => loadStubbed("chat/useSessionActions.session.ts", [], { window: env.window }, {
  "/chatApiClient": { readJson: env.answer({ ok: true }) }, "/approvalCardActions": {}, "/turnExecutionRefreshSignal": {},
});
const sessionArgs = (env) => ({
  selectedSession: { id: "a" }, selectedProjectId: "p1", selectedRuntimeTargetId: "", setError: noop,
  loadState: env.loadState, refreshThreadList: env.refreshThreadList,
});

for (const [name, run] of Object.entries(ACTIONS)) {
  test(`${name}: removing the open chat starts a new one`, async () => {
    const env = setup();
    await run(env, "a");
    assert.deepEqual(env.log, [`load ${NEW}`]);
    assert.equal(env.window.location.search, NEW);
  });

  test(`${name}: after a switch the late answer refreshes the list only`, async () => {
    for (const during of [OPEN_B, "?new=true&project_id=p2"]) {
      const env = setup({ during });
      await run(env, "a");
      assert.deepEqual(env.log, ["list"]);
      assert.equal(env.window.location.search, during);
    }
  });

  test(`${name}: a chat that is still loading when the action starts is kept`, async () => {
    const env = setup({ search: OPEN_B });
    await run(env, "a");
    assert.deepEqual(env.log, ["list"]);
  });

  test(`${name}: another chat of the list refreshes the list only`, async () => {
    const env = setup();
    await run(env, "c");
    assert.deepEqual(env.log, ["list"]);
  });
}

test("a bulk action that also removed the chat opened meanwhile leaves that chat", async () => {
  const env = setup({ during: OPEN_B });
  await performThreadBulkAction({
    readJson: env.answer({ affected_ids: ["a", "b"] }), loadState: env.loadState, refreshThreadList: env.refreshThreadList,
    selection: EMPTY_THREAD_SELECTION, action: "delete", selectedSessionId: "a", newThreadSearch: NEW,
  });
  assert.deepEqual(env.log, [`load ${NEW}`]);
});

test("pin, rename and restore reload the open chat only when it is the changed one", async () => {
  const changes = [
    (env, id) => sidebar(env).handlePinThread({ id }),
    (env, id) => sidebar(env).handleRenameThread({ id, title: "Old" }, "New"),
    (env, id) => restoreThreads({ readJson: env.answer({ affected_ids: [id] }), loadState: env.loadState,
      refreshThreadList: env.refreshThreadList, selectedSessionId: "a", ids: [id] }),
  ];
  for (const change of changes) {
    const other = setup({ during: OPEN_B });
    await change(other, "c");
    assert.deepEqual(other.log, ["list"]);
    const open = setup();
    await change(open, "a");
    assert.deepEqual(open.log, [`silent ${OPEN_A}`]);
  }
});

test("a failed restore refreshes the list and reports the error", async () => {
  const env = setup({ fails: true });
  await assert.rejects(restoreThreads({ readJson: env.answer({}), loadState: env.loadState,
    refreshThreadList: env.refreshThreadList, selectedSessionId: "a", ids: ["a"] }), /Offline/);
  assert.deepEqual(env.log, ["list"]);
});

function applySilently(previousId, nextId) {
  setup();
  const calls = {};
  const ctx = new Proxy({ chatState: previousId ? { selectedSession: { id: previousId } } : null, ttsRequested: { current: true } }, {
    get: (target, key) => (key in target ? target[key] : (value) => { calls[key] = value; }),
  });
  applyLoadedChatState(ctx, { selectedSession: { id: nextId, title: "B" }, selectedProjectId: "p2", selectedRuntimeTargetId: "r2",
    selectedThinkingLevel: "deep", selectedAgentId: "g2" }, undefined, { silent: true, preserveTrace: true });
  return calls;
}

test("a silent load applies the selections when it shows another chat, or the first one", () => {
  for (const previous of ["a", null]) {
    const calls = applySilently(previous, "b");
    assert.equal(calls.setSelectedProjectId, "p2");
    assert.equal(calls.setSelectedRuntimeTargetId, "r2");
    assert.equal(calls.setSelectedThinkingLevel, "deep");
    assert.equal(calls.setSelectedAgentId, "g2");
    assert.equal(calls.setSidebarOpen, false);
  }
});

test("a silent load of the same chat keeps the user's picks and panels", () => {
  const calls = applySilently("b", "b");
  assert.equal("setSelectedProjectId" in calls, false);
  assert.equal("setSidebarOpen" in calls, false);
});

test("list refreshes: an older answer never replaces a newer one, and the open chat stays marked", async () => {
  const window = browser(OPEN_A);
  const pending = [];
  const { refreshThreadList } = loadStubbed("chat/refreshThreadList.ts", [], { window }, {
    "/chatApiClient": { chatApiPath: (value) => value, readJson: () => new Promise((resolve) => { pending.push(resolve); }) },
  });
  let state = { selectedSession: { id: "a" }, activeThreadGroups: [] };
  const update = (change) => { state = change(state); };
  const answer = (title) => ({ activeThreadGroups: [{ projectId: "p1", projectName: "Alpha",
    sessions: [{ id: "a", title, isSelected: true }, { id: "b", title, isSelected: false }] }] });
  const older = refreshThreadList(update);
  const newer = refreshThreadList(update);
  window.location.search = OPEN_B;
  pending[1](answer("new"));
  await newer;
  pending[0](answer("old"));
  await older;
  const rows = state.activeThreadGroups[0].sessions;
  assert.equal(rows[0].title, "new");
  assert.equal(rows.map((row) => row.isSelected).join(), "false,true");
});

const row = (id, extra = {}) => ({ id, title: `Chat ${id}`, preview: "", messageCount: 0, projectName: "", runtimeLabel: "",
  isSelected: false, status: "active", startedAt: "2026-01-05T09:00:00Z", ...extra });
const archivedRows = (view) => view.root.findAllByProps({ className: "thread-archived__row" }).length;
const showMore = (view) => view.root.findByProps({ className: "thread-group__load-more" });
const press = async (...handlers) => {
  await act(async () => { handlers.forEach((handler) => handler()); });
  await flush();
};
const click = (view, label) => press(view.root.findByProps({ "aria-label": label }).props.onClick);

// A server list of archived chats, two per page.
async function archivedView(onRestore) {
  let stored = ["1", "2", "3", "4", "5"];
  const urls = [];
  const { ThreadArchivedView } = load("chat/ThreadArchivedView.tsx", { chatApiClient: { readJson: async (url) => {
    urls.push(url);
    const offset = Number(new URL(url, "http://x").searchParams.get("offset"));
    const ids = stored.slice(offset, offset + 2);
    return { total: stored.length, threads: ids.map((id) => row(id)), nextOffset: offset + ids.length,
      hasMore: offset + ids.length < stored.length };
  } } });
  const restore = async (ids) => { stored = stored.filter((id) => !ids.includes(id)); return { affectedIds: ids }; };
  return { urls, view: await render(ThreadArchivedView, { onBack: noop, onRestore: onRestore ?? restore }) };
}

test("Show more after a restore skips no archived chat", async () => {
  const { view, urls } = await archivedView();
  await click(view, "Restore Chat 1");
  await press(showMore(view).props.onClick);
  assert.match(urls.at(-1), /offset=1&/);
  assert.match(text(view.root), /Chat 2.*Chat 3.*Chat 4/);
  act(() => view.unmount());
});

test("a double click on Show more loads one page", async () => {
  const { view, urls } = await archivedView();
  const { onClick } = showMore(view).props;
  await press(onClick, onClick);
  assert.equal(urls.length, 2);
  assert.equal(archivedRows(view), 4);
  act(() => view.unmount());
});

test("a failed restore keeps the row, says why and can be tried again", async () => {
  const { view } = await archivedView(async () => { throw new Error("Offline"); });
  await click(view, "Restore Chat 1");
  assert.equal(text(view.root.findByProps({ role: "alert" })), "Offline");
  assert.equal(archivedRows(view), 2);
  assert.equal(view.root.findByProps({ "aria-label": "Restore Chat 1" }).props.disabled, false);
  act(() => view.unmount());
});

async function groupView(sessions) {
  const { ThreadGroupSection } = load("chat/ThreadGroupSection.tsx", {},
    { window: { addEventListener: noop, removeEventListener: noop, setTimeout, clearTimeout } });
  const props = (rows, extra = {}) => ({
    group: { projectId: "p1", projectName: "Alpha", sessions: rows, totalThreadCount: rows.length }, onSelect: noop, onPinToggle: noop,
    onRename: noop, onArchive: noop, onExport: noop, onExportAnalysis: noop, onDelete: noop, ...extra,
  });
  const view = await render(ThreadGroupSection, props(sessions));
  const title = () => view.root.findByProps({ className: "thread-group__title-button" });
  return {
    view, title, isOpen: () => title().props["aria-expanded"],
    has: (label) => view.root.findAllByProps({ "aria-label": label }).length > 0,
    refresh: (rows, extra) => act(async () => view.update(createElement(ThreadGroupSection, props(rows, extra)))),
  };
}
const family = (selected) => [row("p", { isSelected: selected === "p",
  subThreads: ["c1", "c2"].map((id) => row(id, { isSelected: selected === id })) }), row("q", { isSelected: selected === "q" })];

test("a collapsed parent stays collapsed on refresh; another selected sub-chat opens it once", async () => {
  const group = await groupView(family("c1"));
  await click(group.view, "Collapse subchats");
  await group.refresh(family("c1"));
  assert.equal(group.has("Expand subchats"), true);
  await group.refresh(family("c2"));
  assert.equal(group.has("Collapse subchats"), true);
  act(() => group.view.unmount());
});

test("a selected parent does not unfold its sub-chats", async () => {
  const group = await groupView(family("p"));
  assert.equal(group.has("Expand subchats"), true);
  act(() => group.view.unmount());
});

test("a collapsed group stays collapsed on refresh and after a search, and opens for a new selection", async () => {
  const group = await groupView(family("p"));
  act(() => group.title().props.onClick());
  await group.refresh(family("p"));
  assert.equal(group.isOpen(), false);
  await group.refresh([row("z")], { searching: true });
  await group.refresh(family("p"));
  assert.equal(group.isOpen(), false);
  await group.refresh(family("q"));
  assert.equal(group.isOpen(), true);
  act(() => group.view.unmount());
});

test("the bulk header counts selected chats the list does not show, with and without a search", async () => {
  delete globalThis.window;
  const { ThreadBulkHeader } = load("chat/ThreadBulkControls.tsx");
  let selection = ["a", "b", "c"].reduce((all, id) => toggleThread(all, { id, projectId: id === "a" ? "p1" : "p2" }), EMPTY_THREAD_SELECTION);
  selection = selectGroupScope(selection, { projectId: "p3", query: "", asOf: "2026-01-05T09:00:00Z", count: 4 });
  const show = async (query, visibleIds, visibleProjectIds) => {
    const view = await render(ThreadBulkHeader, { threadBulk: { selection, selectedCount: 7, query, exit: noop, clear: noop },
      visibleIds, visibleProjectIds });
    const hint = text(view.root.findByType("small"));
    act(() => view.unmount());
    return hint;
  };
  for (const query of ["", "budget"]) assert.equal(await show(query, ["a"], ["p1"]), "6 of them not shown in this list");
  assert.equal(await show("", ["a", "b", "c"], ["p1", "p2", "p3"]), "Shift-click selects a range");
});
