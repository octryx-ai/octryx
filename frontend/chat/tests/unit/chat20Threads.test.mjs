// Chat list rows: similar chats differ by time, context, status and preview without hovering.
import assert from "node:assert/strict";
import fs from "node:fs";
import { test } from "node:test";

import { emptyThreadListText } from "../../src/chat/threadScope.ts";
import { lookalikeTitles, threadPreviewText, threadRowStatus, threadTreeMatches } from "../../src/chat/threadRowSummary.ts";
import { sectionThreads, threadRowTime } from "../../src/chat/threadTime.ts";
import { act, load, noop, render, text } from "./renderGuardHarness.mjs";

const t = (id, title, extra = {}) => ({
  id, title, preview: "", messageCount: 0, projectName: "", runtimeLabel: "", isSelected: false, status: "active",
  startedAt: "2026-01-05T09:00:00Z", ...extra,
});
const byClass = (root, name) => root.findAll((node) => typeof node.type === "string"
  && String(node.props.className ?? "").split(" ").includes(name));

test("row time keeps the clock for the last days and the year for older ones", () => {
  const now = new Date(2026, 9, 8, 15, 40);
  const label = (...at) => threadRowTime(new Date(...at).toISOString(), now).label;
  assert.equal(label(2026, 9, 8, 9, 5), "09:05");
  assert.match(label(2026, 9, 7, 14, 5), /^Wed 14:05$/);
  assert.match(label(2026, 9, 4, 8, 30), /^Sun 08:30$/);
  assert.match(label(2026, 7, 3, 8, 30), /^3 Aug$/);
  assert.match(label(2025, 7, 3, 8, 30), /^3 Aug 2025$/);
  assert.equal(threadRowTime(null, now), null);
  assert.equal(threadRowTime("not a date", now), null);
});

test("pinned chats come first and every section runs from newest to oldest", () => {
  const now = new Date(2026, 9, 8, 15, 40);
  const at = (hour, day = 8) => new Date(2026, 9, day, hour).toISOString();
  const threads = [
    { id: "a", lastActivityAt: at(8) }, { id: "p1", isPinned: true, lastActivityAt: at(8, 1) },
    { id: "b", lastActivityAt: at(12) }, { id: "p2", isPinned: true, lastActivityAt: at(8, 6) }, { id: "none" },
  ];
  assert.deepEqual(sectionThreads(threads, now).map((section) => [section.label, section.threads.map((row) => row.id)]),
    [["Pinned", ["p2", "p1"]], ["Today", ["b", "a"]], ["Earlier", ["none"]]]);
  assert.equal(threads[0].id, "a", "the given list is not reordered");
});

test("the preview is the stored text, never a repeat of the title or an invented line", () => {
  assert.equal(threadPreviewText(t("1", "Hello", { preview: "Hello!\n  How can I help?" })), "Hello! How can I help?");
  assert.equal(threadPreviewText(t("1", "Hello", { preview: " hello ", messageCount: 4 })), "4 messages");
  assert.equal(threadPreviewText(t("1", "Hello", { messageCount: 1 })), "1 message");
  assert.equal(threadPreviewText(t("1", "Hello")), "");
  assert.equal(threadPreviewText(t("1", "Compare the two…", { preview: "Compare the two reports for May" })), "…reports for May");
});

test("a search moves the preview to its match", () => {
  const preview = `${"filler ".repeat(12)}the budget table is ready`;
  const shown = threadPreviewText(t("1", "Report", { preview }), "BUDGET");
  assert.ok(shown.startsWith("…") && shown.indexOf("budget") < 30, shown);
  assert.equal(threadPreviewText(t("1", "Report", { preview: "budget first" }), "budget"), "budget first");
});

test("the status is written out; done and archived chats stay quiet", () => {
  const label = (extra) => threadRowStatus(t("1", "One", extra))?.label ?? null;
  assert.deepEqual(
    [{ runStatus: "in_progress" }, { runStatus: "awaiting_approval" }, { runCompletionReason: "human_input_required" },
      { runStatus: "failed" }, { latestTurnStopped: true }, { runStatus: "stopped" }, { runStatus: "completed" },
      { status: "archived" }].map(label),
    ["Running", "Needs approval", "Needs you", "Failed", "Stopped by a check", "Stopped", null, null]);
});

test("look-alike titles and matching sub-chats are found", () => {
  const threads = [t("1", "Daily report"), t("2", "daily  report"), t("3", "Other", { subThreads: [t("4", "Step", { preview: "Budget" })] })];
  assert.deepEqual([...lookalikeTitles(threads)], ["daily report"]);
  assert.equal(threadTreeMatches(threads[2], "budget"), true);
  assert.equal(threadTreeMatches(threads[0], "budget"), false);
  assert.equal(threadTreeMatches(threads[0], ""), false);
});

test("an empty scoped list says where the matches are", () => {
  const scope = { hiddenChats: 0, workspaceName: "Alpha" };
  assert.equal(emptyThreadListText("zzz", scope), "No chat matches “zzz”.");
  assert.equal(emptyThreadListText("", scope), "No chats yet.");
  assert.equal(emptyThreadListText("zzz", { ...scope, hiddenChats: 2 }),
    "No chat in Alpha matches “zzz”. 2 matches in other workspaces.");
  assert.equal(emptyThreadListText("", { hiddenChats: 1, workspaceName: "" }), "No chats in this workspace yet.");
});

test("the scope switch counts matches while searching", async () => {
  const { ThreadScopeToggle } = load("chat/ThreadScopeToggle.tsx");
  const view = await render(ThreadScopeToggle,
    { allWorkspaces: false, hiddenChats: 1, hiddenWorkspaces: 1, workspaceName: "Alpha", searching: true, onChange: noop });
  assert.equal(text(view.root), "All workspaces · 1 more match");
  act(() => view.unmount());
});

const groupProps = (sessions, extra = {}) => ({
  group: { projectId: "p1", projectName: "Alpha", sessions, totalThreadCount: sessions.length },
  onSelect: noop, onPinToggle: noop, onRename: noop, onArchive: noop, onExport: noop, onExportAnalysis: noop,
  onDelete: noop, onEnterBulk: noop, searching: true, ...extra,
});
const loadSection = () => load("chat/ThreadGroupSection.tsx", {},
  { window: { addEventListener() {}, removeEventListener() {}, setTimeout, clearTimeout } }).ThreadGroupSection;

test("two chats with one title differ in the rendered row, without hover", async () => {
  const view = await render(loadSection(), groupProps([
    t("1", "Daily report", { preview: "North is on track", messageCount: 3, runStatus: "failed" }),
    t("2", "Daily report", { preview: "South needs data", messageCount: 9,
      executionTarget: { kind: "device", deviceName: "Laptop A" } }),
  ]));
  const [first, second] = byClass(view.root, "thread-card");
  assert.match(text(first), /Failed.*3 messages.*North is on track/);
  assert.match(text(second), /Laptop A.*9 messages.*South needs data/);
  assert.equal(byClass(second, "thread-card__device")[0].props["aria-label"], "Runs on device Laptop A");
  assert.equal(byClass(first, "thread-card__time")[0].props.dateTime, "2026-01-05T09:00:00.000Z");
  act(() => view.unmount());
});

test("a search opens the parent of a matching sub-chat, marks the match and folds on the first click", async () => {
  const parent = t("1", "Parent", { subThreads: [t("2", "Step", { preview: "The budget table" })] });
  const view = await render(loadSection(), groupProps([parent], { searchQuery: "budget" }));
  assert.equal(text(view.root.findByType("mark")), "budget");
  act(() => view.root.findByProps({ "aria-label": "Collapse subchats" }).props.onClick());
  assert.equal(view.root.findAllByType("mark").length, 0);
  act(() => view.root.findByProps({ "aria-label": "Expand subchats" }).props.onClick());
  assert.equal(view.root.findAllByType("mark").length, 1);
  act(() => view.unmount());
});

test("archived chats show workspace and preview, and each Restore names its chat", async () => {
  const restored = [];
  const { ThreadArchivedView } = load("chat/ThreadArchivedView.tsx", {
    chatApiClient: { readJson: async () => ({ total: 1, nextOffset: 1, hasMore: false,
      threads: [t("1", "Daily report", { status: "archived", projectName: "Alpha", preview: "North is on track" })] }) },
  });
  const view = await render(ThreadArchivedView, { onBack: noop,
    onRestore: async (ids) => { restored.push(...ids); return { affectedIds: ids }; } });
  assert.match(text(byClass(view.root, "thread-archived__row")[0]), /Daily report.*Alpha.*North is on track/);
  await act(async () => view.root.findByProps({ "aria-label": "Restore Daily report" }).props.onClick());
  assert.deepEqual(restored, ["1"]);
  assert.equal(byClass(view.root, "thread-archived__row").length, 0);
  act(() => view.unmount());
});

test("the scoped styles use tokens only and keep the time visible on hover and focus", () => {
  const css = fs.readFileSync(new URL("../../src/styles/chat/chat20-threads.css", import.meta.url), "utf8");
  assert.doesNotMatch(css, /#[0-9a-f]{3,8}\b|rgba?\(/i);
  assert.match(css, /:hover \.thread-card--summary \.thread-card__time/);
  assert.match(css, /:focus-within \.thread-card--summary \.thread-card__time/);
});

test("identical empty conversations can be distinguished by thread number", async () => {
  const view = await render(loadSection(), groupProps([
    t("1", "Review", { threadNumber: 41 }), t("2", "Review", { threadNumber: 42 }),
  ]));
  const cards = byClass(view.root, "thread-card");
  assert.match(text(cards[0]), /#41/);
  assert.match(text(cards[1]), /#42/);
});

test("a session-only response moves the current marker even on retained sidebar pages", async () => {
  const { mergeBootstrapState } = await import("../../src/chat/mergeChatState.ts");
  const previousState = { selectedSession: { id: "a" }, activeThreadGroups: [
    { sessions: [{ id: "a", isSelected: true, subThreads: [{ id: "b", isSelected: false }] }] },
  ] };
  const nextState = { selectedSession: { id: "b" }, activeThreadGroups: null };
  const [row] = mergeBootstrapState({ previousState, nextState }).activeThreadGroups[0].sessions;
  assert.equal(row.isSelected, false);
  assert.equal(row.subThreads[0].isSelected, true);
  assert.equal(previousState.activeThreadGroups[0].sessions[0].isSelected, true);
});
