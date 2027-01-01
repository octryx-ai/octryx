// Run: node --import ./tests/unit/register-ts.mjs --test tests/unit/workspaceHomeContent.test.mjs
//
// The Workspace home: real totals, active work first, refresh and failure states, both languages.
import assert from "node:assert/strict";
import { afterEach, test } from "node:test";
import { createElement } from "react";

import * as i18n from "../../src/i18n/index.ts";
import { act, flush, load, render, text } from "./renderGuardHarness.mjs";

afterEach(() => act(() => i18n.setLocale("en")));

const CONTEXT = { workspaceId: "ws-a", surface: "desktop", capabilities: ["work.read"] };
const all = (view, match) => view.root.findAll((node) => typeof node.type === "string" && match(node));
const links = (view) => all(view, (node) => node.type === "a");
const item = (id, more = {}) => ({ id, title: `Item ${id}`, source_key: id, project_id: "ws-a", work_state: "development", ...more });

async function recentWork(loadWorkItemsPage) {
  const { RecentWork } = load("modules/work/RecentWork.tsx", { index: i18n, workApi: { loadWorkItemsPage } });
  const view = await render(RecentWork, { context: CONTEXT });
  return { view, refresh: () => all(view, (node) => node.type === "button")[0] };
}

test("open work comes before closed work, foreign items never show and their total is not claimed", async () => {
  const pages = [
    { items: [item("closed", { work_state: "done", updated_at: "2026-02-03" }), item("open", { updated_at: "2026-02-01" })], total: 42 },
    { items: [item("open"), item("foreign", { project_id: "ws-b" })], total: 99 },
  ];
  const { view, refresh } = await recentWork(async () => pages.shift());
  assert.deepEqual(links(view).map((link) => text(link)), ["Item open", "Item closed"]);
  for (const link of links(view)) assert.match(link.props.href, /work_item_id=\w+&workspace_id=ws-a$/);
  assert.match(text(view.root), /42/);
  await act(async () => refresh().props.onClick());
  await flush();
  assert.deepEqual(links(view).map((link) => text(link)), ["Item open"]);
  assert.doesNotMatch(text(view.root), /99|foreign/);
  act(() => view.unmount());
});

test("a failed refresh keeps the shown work, says so and can be repeated", async () => {
  const answers = [async () => ({ items: [item("one")], total: 1 }), async () => { throw new Error("secret detail"); },
    async () => ({ items: [], total: 0 })];
  const calls = [];
  const { view, refresh } = await recentWork((...args) => { calls.push(args); return answers.shift()(); });
  await act(async () => refresh().props.onClick());
  await flush();
  assert.equal(text(all(view, (node) => node.props.role === "alert")[0]), "Work items unavailable.");
  assert.equal(links(view).length, 1);
  assert.doesNotMatch(text(view.root), /secret detail/);
  await act(async () => refresh().props.onClick());
  await flush();
  assert.equal(all(view, (node) => node.props.role === "alert").length, 0);
  assert.match(text(view.root), /No recent work items in this workspace\./);
  assert.deepEqual(calls, Array(3).fill([0, 12, "ws-a"]));
  act(() => view.unmount());
});

test("loading blocks a second request and follows the language, as do states", async () => {
  let answer;
  let calls = 0;
  const { view, refresh } = await recentWork(() => { calls += 1; return new Promise((resolve) => { answer = resolve; }); });
  assert.match(text(view.root), /Loading…/);
  act(() => refresh().props.onClick());
  assert.equal(calls, 1);
  act(() => i18n.setLocale("de"));
  assert.match(text(view.root), /Aktuelle Arbeit.*Wird geladen…/);
  assert.equal(refresh().props["aria-label"], "Arbeitsaufgaben aktualisieren");
  await act(async () => answer({ items: [item("a"), item("b", { work_state: "team_check" })], total: 2 }));
  assert.match(text(view.root), /Item aEntwicklung/);
  assert.match(text(view.root), /Item bTeam check/, "a workflow's own state is not translated");
  act(() => view.unmount());
});

test("the home shows the server's conversation total and changes language while open", async () => {
  const window = {
    location: { search: "?workspace_id=ws-a&workspace_home=1", href: "http://localhost/chat?workspace_id=ws-a&workspace_home=1" },
    history: { state: null, replaceState(_state, _title, url) { window.location.href = String(url); } },
  };
  const listeners = new Set();
  const document = { activeElement: null, addEventListener: (_type, fn) => listeners.add(fn), removeEventListener: (_type, fn) => listeners.delete(fn) };
  const { WorkspaceHome } = load("chat/workspace/WorkspaceHome.tsx", { index: i18n }, { window, document });
  const state = {
    projects: [{ id: "ws-a", name: "Alpha" }],
    activeThreadGroups: [{ projectId: "ws-a", projectName: "Alpha", totalThreadCount: 31, sessions: [{ id: "s", title: "One" }] }],
  };
  const view = await render(WorkspaceHome, { state, admin: false, canReadWork: true });
  const dialog = () => all(view, (node) => node.props.role === "dialog")[0];
  assert.match(text(dialog()), /^AlphaShared workspace · 31 conversations/);
  act(() => i18n.setLocale("de"));
  assert.match(text(dialog()), /^AlphaGemeinsamer Arbeitsbereich · 31 Unterhaltungen/);
  assert.deepEqual(links(view).map((link) => text(link)), ["Wissen", "Arbeitsaufgaben", "Agenten"]);
  const event = { key: "Escape", defaultPrevented: false, preventDefault() { this.defaultPrevented = true; } };
  act(() => listeners.forEach((listener) => listener(event)));
  assert.equal(dialog(), undefined);
  assert.equal(window.location.href, "http://localhost/chat?workspace_id=ws-a");
  assert.equal(listeners.size, 0);
  act(() => view.unmount());
});

test("running conversations are offered for resuming, apart from the recent ones", async () => {
  const { RecentConversations } = load("modules/chat/RecentConversations.tsx", { index: i18n });
  const conversations = [
    { id: "idle", title: "Idle", status: "idle", startedAt: "2026-01-03" },
    { id: "run", title: "Running one", status: "idle", runStatus: "in_progress", startedAt: "2026-01-01" },
  ];
  const view = await render(RecentConversations, { conversations, context: CONTEXT });
  assert.deepEqual(links(view).map((link) => text(link)), ["Running one", "Idle"]);
  assert.deepEqual(all(view, (node) => node.type === "h3").map((node) => text(node)), ["In progress", "Recent conversations"]);
  act(() => view.unmount());
});
