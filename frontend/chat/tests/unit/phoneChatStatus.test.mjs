// Run: node --import ./tests/unit/register-ts.mjs --test tests/unit/phoneChatStatus.test.mjs
//
// The phone names what each chat is doing from the server's own statuses, in words and with a shape per status, and
// narrows a long list by it.
import assert from "node:assert/strict";
import { test } from "node:test";
import { chatFilterCounts, chatStatusText, resumableThread, sessionStatus, threadStatus } from "../../src/mobile/chatStatus.ts";
import { act, icon, load, noop, render, text } from "./renderGuardHarness.mjs";

const TAB_HEADER = { TabHeader: () => null };
const byId = (root, id) => root.findAll((node) => typeof node.type === "string" && node.props["data-testid"] === id);
const chips = (root) => root.findAll((node) => node.type === "button" && node.props["aria-pressed"] !== undefined);
const chip = (root, label) => chips(root).find((node) => text(node).startsWith(label));

test("each server status has its own meaning; an unknown one is said to be unknown", () => {
  const cases = [
    [{ runStatus: "in_progress", status: "active" }, "running"],
    [{ runStatus: "awaiting_subagents" }, "helpers"],
    [{ runStatus: "awaiting_approval" }, "approval"],
    [{ runStatus: "completed", runCompletionReason: "human_input_required" }, "answer"],
    [{ runStatus: "failed" }, "failed"],
    [{ runStatus: "failed", runCompletionReason: "interrupted_by_restart" }, "interrupted"],
    [{ runStatus: "completed", latestTurnStopped: true }, "checked"],
    [{ runStatus: "stopped" }, "stopped"],
    [{ runStatus: "completed", status: "active" }, "done"],
    [{ status: "active" }, "ready"],
    [{ status: "idle", stopReason: "user_cancelled" }, "stopped"],
    [{ status: "archived" }, "archived"],
    [{ status: "active", runStatus: "brand_new_state" }, "unknown"],
    [{ status: "brand_new_state" }, "unknown"],
  ];
  for (const [thread, expected] of cases) assert.equal(threadStatus(thread), expected, JSON.stringify(thread));
  assert.deepEqual(["working", "approval", "waiting"].map(sessionStatus), ["running", "approval", "answer"]);
});

test("no two statuses share their words, in either language", () => {
  const all = ["running", "helpers", "approval", "answer", "failed", "interrupted", "checked", "stopped", "done", "archived", "ready", "unknown"];
  for (const locale of ["en", "de"]) assert.equal(new Set(all.map((status) => chatStatusText(locale, status))).size, all.length, locale);
});

test("the filters count what waits, runs and went wrong", () => {
  const counts = chatFilterCounts(["running", "helpers", "approval", "answer", "failed", "checked", "done", "unknown"]);
  assert.deepEqual(counts, { all: 8, needs: 2, running: 2, problem: 2 });
});

test("the chat to go on with is the newest one that is not archived", () => {
  const threads = [
    { id: "old", lastActivityAt: "2026-11-18T10:00:00Z" },
    { id: "archived", status: "archived", lastActivityAt: "2026-11-20T10:00:00Z" },
    { id: "new", lastActivityAt: "2026-11-19T10:00:00Z" },
  ];
  assert.equal(resumableThread(threads).id, "new");
  assert.equal(resumableThread([threads[1]]), null);
});

const THREADS = [
  { id: "a", title: "Alpha", projectName: "Claims", runStatus: "in_progress" },
  { id: "b", title: "Beta", projectName: "Claims", runStatus: "awaiting_approval" },
  { id: "c", title: "Gamma", projectName: "Claims", runStatus: "failed" },
  { id: "d", title: "Delta", projectName: "Claims", runStatus: "completed" },
];
const listProps = { switcher: null, threads: THREADS, sessions: [], liveSessions: [], localSessions: [], loading: false,
  onOpenThread: noop, onOpenSession: noop, onOpenLive: noop, onOpenLocal: noop, onNewChat: noop };

test("rows tell statuses apart without colour: words and a different shape each", async () => {
  const { ChatRows } = load("mobile/ChatList.tsx", { icons: { Icon: icon } });
  const view = await render(ChatRows, { threads: THREADS, sessions: [], onOpenThread: noop, onOpenSession: noop });
  assert.deepEqual(byId(view.root, "m-chat-status").map(text), ["Running", "Needs your approval", "Failed", "Done"]);
  const shapes = view.root.findAll((node) => node.type === "path").map((node) => node.props.d);
  assert.equal(new Set(shapes).size, THREADS.length);
  act(() => view.unmount());
});

test("a status filter narrows the list, survives a visit to a chat and signing out forgets it", async () => {
  const memory = load("mobile/pageViewMemory.ts");
  const { ChatsPage } = load("mobile/ChatsPage.tsx", { icons: { Icon: icon }, PageHeader: TAB_HEADER, pageViewMemory: memory });
  const first = await render(ChatsPage, listProps);
  assert.deepEqual(chips(first.root).map(text), ["All 4", "Needs you 1", "Running 1", "Problems 1"]);
  await act(async () => chip(first.root, "Needs you").props.onClick());
  assert.deepEqual(byId(first.root, "m-chat-status").map(text), ["Needs your approval"]);
  act(() => first.unmount());

  const again = await render(ChatsPage, { ...listProps, threads: [THREADS[3]] });
  assert.equal(chip(again.root, "Needs you").props["aria-pressed"], true, "a chosen filter without a chat can still be left");
  assert.match(text(again.root), /No chat has this status right now/);
  const all = again.root.findAll((node) => node.type === "button" && text(node) === "Show all chats")[0];
  await act(async () => all.props.onClick());
  assert.deepEqual(byId(again.root, "m-chat-status").map(text), ["Done"]);
  await act(async () => memory.keepChatFilter("problem"));
  act(() => again.unmount());

  memory.clearPageViews();
  assert.equal(memory.keptChatFilter(), "all");
});

test("an open chat list follows a language change; titles stay as they are", async () => {
  const store = load("i18n/localeStore.ts");
  const { ChatsPage } = load("mobile/ChatsPage.tsx", { icons: { Icon: icon }, PageHeader: TAB_HEADER, localeStore: store });
  const view = await render(ChatsPage, listProps);
  act(() => store.setLocale("de"));
  assert.deepEqual(byId(view.root, "m-chat-status").map(text), ["Läuft", "Braucht deine Freigabe", "Fehlgeschlagen", "Fertig"]);
  assert.match(text(view.root), /Alpha[\s\S]*Beta[\s\S]*Gamma[\s\S]*Delta/);
  act(() => view.unmount());
});
