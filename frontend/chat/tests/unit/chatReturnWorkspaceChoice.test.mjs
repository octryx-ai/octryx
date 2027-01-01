// Run: node --import ./tests/unit/register-ts.mjs --test tests/unit/chatReturnWorkspaceChoice.test.mjs
// The Workspace the user chose survives the load of the next chat, slow or failed; and a chat opened from another area
// is one navigation, which a cancelled confirmation never starts. Real hooks and loader, wired as AppContainer does.
import assert from "node:assert/strict";
import { afterEach, test } from "node:test";
import { useState } from "react";

import { appAreaNavigation } from "../../src/chat/appAreaNavigation.ts";
import { useChatReturn } from "../../src/chat/chatReturn.ts";
import { useAreaNavigationState } from "../../src/chat/useAreaNavigationState.ts";
import { useChatBootstrapState } from "../../src/chat/useChatBootstrapState.ts";
import { useChatProjectSelection } from "../../src/chat/useChatProjectSelection.ts";
import { useThreadSidebarActions } from "../../src/chat/useThreadSidebarActions.ts";
import { readStoredWorkspacePreference } from "../../src/features/workspace/activeWorkspace.ts";
import { useActiveWorkspace } from "../../src/features/workspace/useActiveWorkspace.ts";
import { useWorkspaceDraft } from "../../src/features/workspace/workspaceDraft.ts";
import { act, load, noop, render } from "./renderGuardHarness.mjs";

const NONE = [];
const PROJECTS = [{ id: "w1", name: "Alpha", isDefault: true }, { id: "w2", name: "Beta" }];
const WORKSPACE_OF = { s1: "w1", s2: "w2" };
const NEW_IN_W2 = "?new=true&project_id=w2";
const SETTERS = ["setSelectedRuntimeTargetId", "setSelectedThinkingLevel", "setSelectedAgentGroupId", "setSelectedAgentId",
  "setSelectedModeKey", "setRoutingOverridesEnabled", "setRenameValue", "setSending", "setPendingPrompt", "setRenameOpen",
  "setSidebarOpen", "setStatsOpen", "setTaskErrorOpen", "setTraceOpen", "setTtsEnabled"];
const UNUSED = Object.fromEntries(SETTERS.map((name) => [name, noop]));

function browser(search) {
  const events = new EventTarget();
  const stored = new Map();
  const entries = [`https://octryx.test/chat${search}`];
  let at = 0;
  const window = {
    get location() { return new URL(entries[at]); },
    history: {
      state: null,
      pushState(_state, _title, href) { entries.splice(at + 1); entries.push(new URL(href, entries[at]).toString()); at += 1; },
      replaceState(_state, _title, href) { entries[at] = new URL(href, entries[at]).toString(); },
    },
    localStorage: {
      getItem: (key) => stored.get(key) ?? null,
      setItem: (key, value) => stored.set(key, value),
      removeItem: (key) => stored.delete(key),
    },
    addEventListener: (...args) => events.addEventListener(...args),
    removeEventListener: (...args) => events.removeEventListener(...args),
    dispatchEvent: (event) => events.dispatchEvent(event),
  };
  return { window, entries, search: () => window.location.search, step: (by) => { at += by; window.dispatchEvent(new Event("popstate")); } };
}

const sessionState = (id) => ({
  requestedSessionNotFound: false, newThread: false,
  selectedSession: { id, title: `Chat ${id}`, projectId: WORKSPACE_OF[id], status: "idle" },
  selectedSessionIsRunning: false, selectedMessages: [], selectedProjectId: WORKSPACE_OF[id], selectedWorkspace: null,
});

function answerOf(url, roles) {
  const { pathname, searchParams } = new URL(url, "https://octryx.test");
  const view = pathname.match(/\/sessions\/([^/]+)\/view$/);
  if (view) return sessionState(view[1]);
  if (!pathname.endsWith("/bootstrap")) return {};
  const shown = searchParams.get("new")
    ? { newThread: true, selectedSession: null, selectedMessages: [], selectedProjectId: searchParams.get("project_id") ?? "" }
    : sessionState(searchParams.get("session_id") ?? "s1");
  return { ...shown, projects: PROJECTS, agentOptions: [], archivedThreads: [], archivedThreadCount: 0, currentUser: { id: "u1", roles },
    activeThreadGroups: [{ projectId: "w1", projectName: "Alpha", sessions: [{ id: "s1", title: "Chat s1" }] }] };
}

let opened = null;
afterEach(() => { opened?.close(); opened = null; });

async function openApp(search, { allowGlobal = false, draft = false } = {}) {
  const page = browser(search);
  const app = { ...page, calls: [], sent: [], headers: [], prompts: 0, confirms: true, fails: false, held: null };
  page.window.confirm = () => { app.prompts += 1; return app.confirms; };
  globalThis.window = page.window;
  globalThis.fetch = async (url, init) => {
    app.calls.push(String(url));
    if (String(url) === "/chat/api/send") app.sent.push(JSON.parse(init.body));
    const { fails, held } = app;
    if (held) await held;
    if (fails) return { ok: false, status: 502, statusText: "Bad Gateway", json: async () => ({ detail: "down" }) };
    return { ok: true, status: 200, statusText: "OK", json: async () => answerOf(String(url), allowGlobal ? ["admin"] : []) };
  };
  function App() {
    const [chatState, setChatState] = useState(null);
    const [selectedProjectId, setSelectedProjectId] = useState("");
    const [, setLoading] = useState(false);
    const [error, setError] = useState(null);
    const { navigation, setNavigation } = useAreaNavigationState();
    const { loadState } = useChatBootstrapState({ ...UNUSED, chatState, setChatState, setSelectedProjectId, setLoading, setError });
    const session = chatState?.selectedSession ?? null;
    const projects = chatState?.projects ?? NONE;
    const chatVisible = navigation.area === "chat";
    useWorkspaceDraft(draft);
    const { handleThreadSelect } = useThreadSidebarActions({ selectedSessionId: session?.id ?? null, selectedProjectId,
      selectedRuntimeTargetId: "", canDeleteThreads: false, readJson: async () => ({}), loadState });
    useChatProjectSelection({ sessionProjectId: session?.projectId, userId: chatState?.currentUser?.id, projects, selectedProjectId, setSelectedProjectId,
      setSelectedAgentGroupId: noop, setSelectedAgentId: noop, setRoutingOverridesEnabled: noop,
      selectedSessionId: session?.id ?? null, allowGlobalProjectSelection: allowGlobal, chatVisible,
      selectedRuntimeTargetId: "", loadState });
    const chat = useChatReturn({ chatVisible, session, projects, allowGlobal, runtimeTargetId: "", loadState, setSelectedProjectId });
    const navigate = appAreaNavigation({ activeArea: navigation.area, setNavigation, setProfileDropdownOpen: noop,
      setSidebarOpen: noop, ...chat });
    const [header, choose] = useActiveWorkspace(projects, selectedProjectId);
    app.headers.push(header);
    Object.assign(app, { sessionId: session?.id ?? null, selectedProjectId, error, area: navigation.area, header, loadState,
      actions: { choose, handleThreadSelect, ...navigate } });
    return null;
  }
  const settle = () => act(async () => { for (let i = 0; i < 5; i += 1) await new Promise((resolve) => setTimeout(resolve, 0)); });
  const run = async (step) => { await act(async () => { step(); }); await settle(); };
  const view = await render(App, {});
  await settle();
  app.open = (area) => run(() => app.actions.openAreaPage(area));
  app.choose = (id) => run(() => app.actions.choose(id));
  app.select = (id) => run(() => { void app.actions.handleThreadSelect({ id }); });
  // As AppContainer hands it to the companion.
  app.openFromCompanion = (id) => run(() => { void app.actions.handleThreadSelect({ id }, app.actions.openChatAddress); });
  app.streamRefresh = () => run(() => { void app.loadState("?session_id=s1", { preserveTrace: true, silent: true, sessionOnly: true }); });
  app.go = (by) => run(() => app.step(by));
  // The real send of a new chat, with the Workspace the shell hands to the composer.
  app.send = (prompt) => run(() => {
    const { sendMessage } = load("chat/messageSendActions.ts", {}, { window: page.window, fetch: globalThis.fetch, performance });
    void sendMessage({
      composerValue: prompt, setComposerValue: noop, draftAttachments: [], setDraftAttachments: noop, editingMessage: null,
      setEditingMessage: noop, selectedSession: null, selectedProjectId: app.selectedProjectId, selectedRuntimeTargetId: "",
      selectedThinkingLevel: "light", selectedAgentId: "", selectedWorkflowKey: "", routingOverridesEnabled: false, sending: false,
      setSending: noop, setPendingPrompt: noop, setError: noop, setGenerateTaskResult: noop, composerHistory: [],
      setComposerHistory: noop, setComposerHistoryIndex: noop, composerNavigationDraftRef: { current: "" },
      composerDraftKey: "draft", chatHistoryStorageKey: "history", applyState: noop, sendGuard: { inFlight: false, draftKey: null },
    });
  });
  app.hold = () => {
    let release;
    app.held = new Promise((resolve) => { release = resolve; });
    return () => run(() => { app.held = null; release(); });
  };
  app.close = () => act(() => view.unmount());
  app.calls.length = 0;
  opened = app;
  return app;
}

// Chat s1 is open in w1; the user moves to Knowledge and chooses another Workspace there.
async function chooseElsewhere(id, options) {
  const app = await openApp("?session_id=s1", options);
  assert.equal(app.header, "w1");
  await app.open("knowledge");
  await app.choose(id);
  assert.equal(app.header, id);
  assert.deepEqual([app.sessionId, app.calls], ["s1", []], "the open chat stays loaded in the background");
  app.headers.length = 0;
  return app;
}

function assertChoice(app, id) {
  assert.equal(readStoredWorkspacePreference(), id);
  assert.deepEqual([...new Set(app.headers)], [id], "the header never shows another Workspace");
}

test("a slow return to Chat never moves the Workspace back to the one of the old chat", async () => {
  const app = await chooseElsewhere("w2");
  const release = app.hold();
  await app.open("chat");
  assert.equal(app.sessionId, "s1", "still loading");
  assert.equal(app.search(), NEW_IN_W2);
  assertChoice(app, "w2");
  await release();
  assert.deepEqual([app.sessionId, app.selectedProjectId], [null, "w2"]);
  assert.equal(app.search(), NEW_IN_W2);
  assert.equal(app.calls.length, 1);
  assertChoice(app, "w2");
});

test("a failed return to Chat keeps the choice, and the next return tries again", async () => {
  const app = await chooseElsewhere("w2");
  app.fails = true;
  await app.open("chat");
  assert.ok(app.error);
  assert.deepEqual([app.sessionId, app.selectedProjectId], ["s1", "w1"], "the loaded chat is untouched");
  assert.equal(app.search(), NEW_IN_W2);
  assertChoice(app, "w2");
  app.fails = false;
  await app.streamRefresh();
  assert.equal(app.search(), NEW_IN_W2, "a refresh of the old chat does not take the address");
  assertChoice(app, "w2");
  await app.open("knowledge");
  await app.open("chat");
  assert.deepEqual([app.sessionId, app.selectedProjectId], [null, "w2"]);
  assertChoice(app, "w2");
});

test("a refresh of the old chat does not cancel the load of the new one", async () => {
  const app = await chooseElsewhere("w2");
  const release = app.hold();
  await app.open("chat");
  await app.streamRefresh();
  assert.equal(app.calls.length, 1, "only the new chat is requested");
  await release();
  assert.equal(app.sessionId, null);
  assertChoice(app, "w2");
});

test("after a failed load the user can still go back to the old chat and its Workspace", async () => {
  const app = await chooseElsewhere("w2");
  app.fails = true;
  await app.open("chat");
  app.fails = false;
  await app.select("s1");
  assert.equal(app.sessionId, "s1");
  assert.equal(new URLSearchParams(app.search()).get("session_id"), "s1");
  assert.equal(app.header, "w1");
  assert.equal(readStoredWorkspacePreference(), "w1");
});

test("a choice only the address names is kept when the load fails", async () => {
  const app = await openApp("?area=knowledge&workspace_id=w2");
  app.headers.length = 0;
  app.fails = true;
  await app.open("chat");
  assert.equal(app.search(), NEW_IN_W2);
  assertChoice(app, "w2");
  await app.open("knowledge");
  assertChoice(app, "w2");
});

test("an unsent chat is sent to the Workspace that Back restored in the header", async () => {
  const app = await openApp("?new=true&project_id=w1");
  assert.deepEqual([app.sessionId, app.selectedProjectId], [null, "w1"]);
  await app.open("knowledge");
  await app.choose("w2");
  await app.open("work");
  await app.choose("w1");
  await app.go(-1);
  assert.deepEqual([app.area, app.header], ["knowledge", "w2"]);
  app.headers.length = 0;
  await app.open("chat");
  assert.deepEqual([app.area, app.sessionId, app.selectedProjectId], ["chat", null, "w2"]);
  assert.equal(app.search(), "?workspace_id=w2");
  assertChoice(app, "w2");
  assert.deepEqual(app.calls, [], "the unsent chat is not loaded again");
  await app.send("Hello");
  assert.deepEqual(app.sent.map((body) => [body.session_id, body.project_id]), [["", "w2"]]);
});

test("switching the Workspace beside an open chat keeps the choice when the load fails", async () => {
  const app = await openApp("?session_id=s1");
  app.fails = true;
  await app.choose("w2");
  assert.equal(app.sessionId, "s1");
  assert.equal(app.search(), NEW_IN_W2);
  assert.equal(app.header, "w2");
  assert.equal(readStoredWorkspacePreference(), "w2");
  app.headers.length = 0;
  await app.open("knowledge");
  assertChoice(app, "w2");
});

test("after a failed switch the old chat's Workspace can be chosen again", async () => {
  const app = await openApp("?session_id=s1");
  app.fails = true;
  await app.choose("w2");
  app.fails = false;
  await app.choose("w1");
  assert.equal(app.search(), "?new=true&project_id=w1", "a choice like any other: a new chat there");
  assert.deepEqual([app.sessionId, app.header], [null, "w1"]);
});

test("Global: a failed load leaves the open chat its Workspace; a loaded new chat has none", async () => {
  const app = await chooseElsewhere("", { allowGlobal: true });
  app.fails = true;
  await app.open("chat");
  assert.deepEqual([app.sessionId, app.selectedProjectId], ["s1", "w1"]);
  assertChoice(app, "");
  app.fails = false;
  await app.open("knowledge");
  await app.open("chat");
  assert.deepEqual([app.sessionId, app.selectedProjectId], [null, ""]);
  assertChoice(app, "");
});

test("a chat opened from the companion is one navigation; Back leads to the area before", async () => {
  const app = await chooseElsewhere("w2");
  const before = app.entries.length;
  await app.openFromCompanion("s2");
  assert.deepEqual([app.area, app.sessionId], ["chat", "s2"]);
  assert.equal(app.entries.length, before + 1);
  assert.deepEqual(app.calls, ["/chat/api/sessions/s2/view"], "no new chat is requested");
  assertChoice(app, "w2");
  await app.go(-1);
  assert.equal(app.area, "knowledge");
  assert.equal(app.sessionId, "s2");
});

test("a chat from the companion that does not load leaves the choice and the loaded chat alone", async () => {
  const app = await chooseElsewhere("w2");
  app.fails = true;
  await app.openFromCompanion("s2");
  assert.ok(app.error);
  assert.deepEqual([app.area, app.sessionId, app.selectedProjectId], ["chat", "s1", "w1"]);
  assert.equal(app.search(), "?session_id=s2");
  assertChoice(app, "w2");
});

test("cancelling the confirmation changes nothing; confirming opens the chat", async () => {
  const app = await chooseElsewhere("w2", { draft: true });
  const entries = [...app.entries];
  app.confirms = false;
  await app.openFromCompanion("s2");
  assert.equal(app.prompts, 1);
  assert.deepEqual(app.calls, [], "nothing is loaded");
  assert.deepEqual(app.entries, entries);
  assert.deepEqual([app.area, app.sessionId, app.selectedProjectId], ["knowledge", "s1", "w1"]);
  assert.equal(readStoredWorkspacePreference(), "w2");
  app.confirms = true;
  await app.openFromCompanion("s2");
  assert.deepEqual([app.prompts, app.area, app.sessionId], [2, "chat", "s2"]);
  assert.equal(app.entries.length, entries.length + 1);
});
