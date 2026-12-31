// Run: node --import ./tests/unit/register-ts.mjs --test tests/unit/chatReturnNavigation.test.mjs
// Going back to the Chat area names the open chat in the address, but only in the Workspace the user is in; and the
// address controller itself: one entry and one event per new address, Back within one area.
import assert from "node:assert/strict";
import { test } from "node:test";

import { AREA_TAB_EVENT } from "../../src/areaTabEvent.ts";
import { areaSwitchHref } from "../../src/features/navigation/areaNavigation.ts";
import { act, load, noop, render } from "./renderGuardHarness.mjs";

const BASE = "https://octryx.test/chat";
const PROJECTS = [{ id: "w1" }, { id: "w2" }];
const CHAT_A = { id: "s1", projectId: "w1" };

function browser(search) {
  const events = new EventTarget();
  const entries = [`${BASE}${search}`];
  let at = 0;
  const window = {
    get location() { return new URL(entries[at]); },
    history: {
      state: null,
      pushState(_state, _title, href) { entries.splice(at + 1); entries.push(new URL(href, entries[at]).toString()); at += 1; },
      replaceState(_state, _title, href) { entries[at] = new URL(href, entries[at]).toString(); },
    },
    localStorage: { getItem: () => null, setItem: noop, removeItem: noop },
    addEventListener: (...args) => events.addEventListener(...args),
    removeEventListener: (...args) => events.removeEventListener(...args),
    dispatchEvent: (event) => events.dispatchEvent(event),
  };
  const go = (step) => act(async () => { at += step; window.dispatchEvent(new Event("popstate")); });
  return { window, entries, go, search: () => window.location.search };
}

// The real address state, chat return and navigation with a stubbed load. The Workspace sync and the real load are
// covered in chatReturnWorkspaceChoice.test.mjs.
async function openApp(search, { session = CHAT_A, allowGlobal = false } = {}) {
  const page = browser(search);
  const globals = { window: page.window, Event, CustomEvent };
  const { useAreaNavigationState } = load("chat/useAreaNavigationState.ts", {}, globals);
  const { useChatReturn } = load("chat/chatReturn.ts", {}, globals);
  const { appAreaNavigation } = load("chat/appAreaNavigation.ts", {}, globals);
  const app = { ...page, session, loads: [], projectChoices: [], onLoad: noop };
  function App() {
    const { navigation, setNavigation } = useAreaNavigationState();
    app.navigation = navigation;
    const chat = useChatReturn({
      chatVisible: navigation.area === "chat", session: app.session, projects: PROJECTS, allowGlobal, runtimeTargetId: "",
      loadState: async (next, options) => { app.loads.push(next); app.onLoad(); options?.onApplied?.(); },
      setSelectedProjectId: (id) => app.projectChoices.push(id),
    });
    app.actions = appAreaNavigation({ activeArea: navigation.area, setNavigation, setProfileDropdownOpen: noop,
      setSidebarOpen: noop, ...chat });
    return null;
  }
  const view = await render(App, {});
  app.open = (area, params) => act(async () => app.actions.openAreaPage(area, params));
  // What the Workspace switch does to the address of the shown area.
  app.chooseWorkspace = (id) => {
    const url = new URL(page.window.location.href);
    if (id) url.searchParams.set("workspace_id", id); else url.searchParams.delete("workspace_id");
    page.window.history.replaceState(null, "", url.toString());
  };
  app.close = () => act(() => view.unmount());
  return app;
}

test("back in Chat the address names the open chat again, and Back still leads through the other area", async () => {
  const app = await openApp("?session_id=s1&workspace_id=w1");
  await app.open("knowledge");
  assert.equal(app.search(), "?area=knowledge&workspace_id=w1", "another area never carries the chat");
  await app.open("chat");
  assert.equal(app.search(), "?workspace_id=w1&session_id=s1");
  assert.deepEqual(app.loads, [], "the loaded chat is not loaded again");
  await app.go(-1);
  assert.equal(app.navigation.area, "knowledge");
  await app.go(-1);
  assert.equal(app.search(), "?session_id=s1&workspace_id=w1");
  app.close();
});

test("the chat that is loaded now is named, never an older one from the address", async () => {
  const app = await openApp("?area=knowledge&session_id=s-old&workspace_id=w1");
  await app.open("chat");
  assert.equal(app.search(), "?workspace_id=w1&session_id=s1");
  app.close();

  const empty = await openApp("?area=knowledge&session_id=s-old&workspace_id=w1", { session: null });
  await empty.open("chat");
  assert.equal(empty.search(), "?workspace_id=w1", "an unsent chat names no session");
  assert.deepEqual(empty.loads, []);
  empty.close();
});

test("after a Workspace change elsewhere Chat starts a new chat there", async () => {
  const app = await openApp("?session_id=s1&workspace_id=w1");
  await app.open("knowledge");
  app.chooseWorkspace("w2");
  await app.open("chat");
  assert.equal(app.search(), "?new=true&project_id=w2");
  assert.deepEqual(app.loads, ["?new=true&project_id=w2"]);
  assert.deepEqual(app.projectChoices, []);
  app.close();
});

test("a direct entry into an area does not open the chat of another Workspace", async () => {
  // The server's bootstrap selects the latest chat, whatever Workspace the address names.
  const app = await openApp("?area=knowledge&workspace_id=w2");
  await app.open("chat");
  assert.equal(app.search(), "?new=true&project_id=w2");
  assert.deepEqual(app.loads, ["?new=true&project_id=w2"]);
  app.close();
});

test("a chat without an active Workspace of its own stays open while the choice is unchanged", async () => {
  for (const projectId of [null, "w-archived"]) {
    const app = await openApp("?session_id=s9&workspace_id=w1", { session: { id: "s9", projectId } });
    await app.open("work");
    await app.open("chat");
    assert.equal(app.search(), "?workspace_id=w1&session_id=s9", String(projectId));
    await app.open("work");
    app.chooseWorkspace("w2");
    await app.open("chat");
    assert.equal(app.search(), "?new=true&project_id=w2", String(projectId));
    app.close();
  }
});

test("a Workspace the user cannot see is no choice, so the open chat stays", async () => {
  const app = await openApp("?area=knowledge&workspace_id=w-gone");
  await app.open("chat");
  assert.equal(new URLSearchParams(app.search()).get("session_id"), "s1");
  assert.deepEqual(app.loads, []);
  app.close();
});

async function returnUnderGlobal(allowGlobal, onLoad) {
  const page = browser("?area=knowledge");
  const globals = { window: page.window };
  const loads = [];
  const choices = [];
  const { useChatReturn } = load("chat/chatReturn.ts", {
    activeWorkspace: { readUrlWorkspaceId: () => "", readStoredWorkspacePreference: () => "" },
  }, globals);
  let chat;
  function Probe() {
    chat = useChatReturn({ chatVisible: false, session: CHAT_A, projects: PROJECTS, allowGlobal, runtimeTargetId: "",
      loadState: async (search, options) => { loads.push(search); onLoad?.(page); options?.onApplied?.(); },
      setSelectedProjectId: (id) => choices.push(id) });
    return null;
  }
  const view = await render(Probe, {});
  const { sessionId, newChatSearch } = chat.chatReturn();
  if (newChatSearch) {
    page.window.history.pushState(null, "", newChatSearch);
    await act(async () => chat.loadNewChat(newChatSearch));
  }
  act(() => view.unmount());
  return { sessionId, newChatSearch, loads, choices };
}

test("Global starts a new chat without a Workspace, only with the right to it", async () => {
  const admin = await returnUnderGlobal(true);
  assert.equal(admin.newChatSearch, "?new=true");
  assert.deepEqual(admin.loads, ["?new=true"]);
  assert.deepEqual(admin.choices, [""]);

  const member = await returnUnderGlobal(false);
  assert.equal(member.sessionId, "s1");
  assert.equal(member.newChatSearch, null);

  const moved = await returnUnderGlobal(true, (page) => page.window.history.pushState(null, "", "?session_id=s2"));
  assert.deepEqual(moved.choices, [], "a chat opened meanwhile keeps its Workspace");
});

test("areaSwitchHref: the open chat replaces the one in the address, for Chat only", () => {
  const from = `${BASE}?area=admin&session_id=s-old&workspace_id=w1`;
  assert.equal(areaSwitchHref(from, "chat", {}, "s1"), `${BASE}?workspace_id=w1&session_id=s1`);
  assert.equal(areaSwitchHref(from, "chat", {}, null), `${BASE}?workspace_id=w1`);
  assert.equal(areaSwitchHref(from, "chat", { session_id: "s2" }, "s1"), `${BASE}?workspace_id=w1&session_id=s2`);
  assert.equal(areaSwitchHref(from, "work", {}, "s1"), `${BASE}?area=work&workspace_id=w1`);
});

test("Back within one area restores the page and counts as a new visit", async () => {
  const app = await openApp("?area=work&work_view=runs");
  await app.open("work", { work_view: "plans" });
  assert.equal(app.search(), "?area=work&work_view=plans");
  const { visit } = app.navigation;
  await app.go(-1);
  assert.equal(app.search(), "?area=work&work_view=runs");
  assert.equal(app.navigation.area, "work");
  assert.equal(app.navigation.visit, visit + 1, "the visit remounts the page, which reads the restored address");
  app.close();
});

test("pushAreaAddress adds one entry and tells the readers once; the same address does neither", () => {
  const page = browser("?area=work");
  const { pushAreaAddress } = load("features/navigation/areaNavigation.ts", {}, { window: page.window, Event });
  let told = 0;
  page.window.addEventListener(AREA_TAB_EVENT, () => { told += 1; });
  pushAreaAddress(`${BASE}?area=work`);
  assert.deepEqual([page.entries.length, told], [1, 0]);
  pushAreaAddress(`${BASE}?area=agents`);
  assert.deepEqual([page.entries.length, told], [2, 1]);
  assert.equal(page.search(), "?area=agents");
});
