// Run: node --import ./tests/unit/register-ts.mjs --test tests/unit/areaNavigationHost.test.mjs
// Area switches of the app shell against a browser history: the same page opened twice, the active area, Back and
// Forward, the Agents page in the address, and a chat that loads while the user moves on.
import assert from "node:assert/strict";
import { test } from "node:test";
import { createElement } from "react";

import { useChatBootstrapState } from "../../src/chat/useChatBootstrapState.ts";
import { adminPanelArea, areaForRole } from "../../src/chat/workspaceDestinations.ts";
import { act, flush, load, noop, render } from "./renderGuardHarness.mjs";

function browser(search) {
  const events = new EventTarget();
  const entries = [`https://octryx.test/chat${search}`];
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
    setTimeout, clearTimeout,
  };
  const go = (step) => act(async () => { at += step; window.dispatchEvent(new Event("popstate")); });
  return { window, entries, go, search: () => window.location.search };
}

// The real navigation controller, state and admin tab hook, wired as AppContainer and the admin panel wire them.
async function openApp(search, { isAdmin = true } = {}) {
  const page = browser(search);
  const globals = { window: page.window, Event };
  const { useAreaNavigationState } = load("chat/useAreaNavigationState.ts", {}, globals);
  const { appAreaNavigation } = load("chat/appAreaNavigation.ts", {}, globals);
  const { useAdminPanelCore } = load("admin/hooks/useAdminPanelContainerCore.ts", {
    adminAgentFormsArgs: { adminAgentFormsArgs: () => ({}) },
    useAdminAgentForms: { useAdminAgentForms: () => ({}) },
    useAdminPanelContainerControllers: {}, useAdminPanelContainerDerived: {}, useAdminPanelContainerEffects: {},
    useAdminPanelContainerSlices: { useAdminPanelContainerSlices: () => ({ agentState: {}, connectorCoreState: {} }) },
    adminPanelHelpers: {},
  }, globals);
  const app = { ...page, shown: [] };
  function Panel({ area, tab, visit }) {
    app.panel = useAdminPanelCore(area, tab, isAdmin, visit);
    return null;
  }
  function App() {
    const { navigation, setNavigation } = useAreaNavigationState();
    app.navigation = navigation;
    app.actions = appAreaNavigation({ activeArea: navigation.area, setNavigation, setProfileDropdownOpen: noop, setSidebarOpen: noop });
    const shown = areaForRole(navigation.area, isAdmin, navigation.tab);
    app.shown.push(shown);
    const area = adminPanelArea(shown, navigation.tab, isAdmin);
    return area ? createElement(Panel, { key: area, ...navigation, area }) : null;
  }
  const view = await render(App, {});
  app.run = (step) => act(async () => step(app));
  app.close = () => act(() => view.unmount());
  return app;
}

test("opening an admin page again shows it after the user moved to another tab", async () => {
  const app = await openApp("?area=chat");
  await app.run(({ actions }) => actions.openSettingsTab("observabilityOverview"));
  assert.equal(app.search(), "?area=operations&tab=observabilityOverview");
  await app.run(({ panel }) => panel.setTab("observabilityHealth"));
  assert.equal(app.search(), "?area=operations&tab=observabilityHealth");

  await app.run(({ actions }) => actions.openSettingsTab("observabilityOverview"));
  assert.equal(app.panel.tab, "observabilityOverview");
  assert.equal(app.search(), "?area=operations&tab=observabilityOverview");
  await app.go(-1);
  assert.equal(app.panel.tab, "observabilityHealth", "Back returns to the tab the user left");
  app.close();
});

test("a page found by area and params opens its admin tab, also inside the open area", async () => {
  const app = await openApp("?area=operations&tab=observabilityOverview&workspace_id=w1");
  await app.run(({ actions }) => actions.openAreaPage("operations", { tab: "observabilityHealth" }));
  assert.equal(app.panel.tab, "observabilityHealth");
  await app.run(({ actions }) => actions.openAreaPage("admin", { tab: "users" }));
  assert.equal(app.panel.tab, "users");
  assert.equal(app.search(), "?area=admin&workspace_id=w1&tab=users");
  await app.run(({ actions }) => actions.openSettingsTab("adminModels"));
  assert.equal(app.panel.tab, "providers", "an alias still opens its page");
  app.close();
});

test("an old Workflows link to an Agents page opens it under Agents and corrects the address in place", async () => {
  const app = await openApp("?area=workflows&tab=skills&workspace_id=w1#top");
  assert.equal(app.navigation.area, "agents");
  assert.equal(app.panel.tab, "skills");
  assert.equal(app.search(), "?area=agents&tab=skills&workspace_id=w1");
  assert.equal(app.window.location.hash, "#top");
  assert.equal(app.entries.length, 1, "no extra history entry");
  // The same link inside the app, and one entry further back in the history.
  await app.run(({ actions }) => actions.openAreaPage("workflows", { tab: "toolCatalog" }));
  assert.equal(app.search(), "?area=agents&workspace_id=w1&tab=toolCatalog");
  await app.run(({ actions }) => actions.openSettingsTab("workflowChecks"));
  assert.deepEqual([app.navigation.area, app.panel.tab], ["workflows", "workflowChecks"]);
  app.entries[1] = "https://octryx.test/chat?area=workflows&tab=agents&agent_id=a1";
  await app.go(-1);
  assert.deepEqual([app.navigation.area, app.panel.tab], ["agents", "agents"]);
  assert.equal(app.search(), "?area=agents&tab=agents&agent_id=a1");
  app.close();
});

test("Workflows without a page opens its list; a member's builder link never opens the admin panel", async () => {
  const admin = await openApp("?area=workflows");
  assert.equal(admin.panel.tab, "workflowList");
  assert.equal(admin.search(), "?area=workflows&tab=workflowList");
  admin.close();
  for (const search of ["?area=workflows&tab=agents", "?area=agents&tab=skills", "?area=workflows&tab=workflowList", "?area=workflows"]) {
    const member = await openApp(search, { isAdmin: false });
    assert.equal(member.shown.at(-1), "agents", search);
    assert.equal(member.panel, undefined, search);
    member.close();
  }
});

test("the active area without a page keeps its address, history and page", async () => {
  for (const search of ["?area=work&work_view=epics", "?area=coding&coding_view=rules", "?session_id=s1"]) {
    const app = await openApp(search);
    const { area, visit } = app.navigation;
    for (const params of [undefined, {}]) await app.run(({ actions }) => actions.openAreaPage(area, params));
    assert.equal(app.search(), search);
    assert.equal(app.entries.length, 1);
    assert.equal(app.navigation.visit, visit);
    await app.run(({ actions }) => actions.openAreaPage("work", { work_view: "board" }));
    assert.equal(app.navigation.visit, visit + 1, "a named page is a new visit");
    app.close();
  }
});

test("Back and Forward restore the area together with its tab", async () => {
  const app = await openApp("?area=operations&tab=operationsLive", { isAdmin: false });
  await app.run(({ actions }) => actions.openAreaPage("work", { work_view: "runs" }));
  assert.equal(app.navigation.area, "work");
  app.shown.length = 0;
  await app.go(-1);
  assert.deepEqual(app.shown, ["operations"], "the role check never sees the old tab with the restored area");
  assert.equal(app.panel.tab, "operationsLive");
  await app.go(1);
  assert.equal(app.navigation.area, "work");
  assert.equal(app.search(), "?area=work&work_view=runs");
  app.close();
});

test("a restored platform page stays closed for a member", async () => {
  const app = await openApp("?area=operations&tab=observabilityAudit", { isAdmin: false });
  await app.run(({ actions }) => actions.openAreaPage("agents"));
  await app.go(-1);
  assert.equal(app.shown.at(-1), "chat");
  assert.equal(app.panel, undefined, "the admin panel never opened");
  app.close();
});

test("the rail, the compact menu and the page finder share one navigate function", async () => {
  const seen = {};
  const capture = (name) => (props) => { seen[name] = props; return props.children ?? null; };
  const names = ["BootstrapUnavailable", "AdminAreaWorkspace", "AreaRail", "CompactAreaMenu", "AgentsAreaWorkspace",
    "PageHelpDrawer", "AppContainerOverlays", "CodingWorkspaceEntry", "WorkAreaWorkspace", "SpecStudioPage", "SpecStudioRender",
    "PersonalSettingsWorkspace", "SetupGuidePage", "AdminReturnFrame", "ChatAppArea", "CompanionHost", "WorkspaceHome"];
  const { AppContainerView } = load("chat/AppContainerView.tsx", {
    ...Object.fromEntries(names.map((name) => [name, { [name]: capture(name) }])),
    PageShortcuts: { ShortcutHost: capture("ShortcutHost") },
    usePageHelp: { usePageHelp: () => [false, noop], useHelpPage: () => null },
    adminReturn: { currentAdminReturn: () => null },
    specStudioAddress: { specStudioAddress: () => null },
  }, { window: browser("?area=admin").window });
  const openAreaPage = () => {};
  const openChatSession = () => {};
  const view = await render(AppContainerView, {
    chatState: { currentUser: { id: "u1", username: "u", roles: ["admin"] }, projects: [{ id: "p1" }], selectedProjectId: "p1" },
    activeArea: "admin", adminPanelInitialTab: "users", pageVisit: 3, activeBranding: { app_name: "App" },
    setActiveArea: openAreaPage, openChatSession, loadState: noop,
  });
  assert.equal(seen.CompanionHost.onOpenSession, openChatSession, "the companion opens a chat without an area switch before it");
  assert.equal(seen.AreaRail.setActiveArea, openAreaPage);
  assert.equal(seen.CompactAreaMenu.onSelectArea, openAreaPage);
  assert.equal(seen.ShortcutHost.navigate, openAreaPage);
  assert.equal(seen.AdminAreaWorkspace.pageVisit, 3);
  act(() => view.unmount());
});

const AGENTS_PARTS = ["AreaTitle", "WorkspaceDataClassificationCard", "ChooseWorkspaceLine", "AgentsClaims",
  "AgentsConnectedClients", "AgentsHandoffs", "AgentsHandoffPolicy", "AgentsInstallClient", "AgentsMessageBoard",
  "AgentsSeatRefusal", "AgentsWorkspacePolicy", "WorkspaceContentHandling", "DeviceRunsPolicyCard", "PageHeader",
  "LoadingState", "EmptyLine"];

async function openAgents(page) {
  let menu;
  const { AgentsAreaWorkspace } = load("chat/agents/AgentsAreaWorkspace.tsx", {
    ...Object.fromEntries(AGENTS_PARTS.map((name) => [name, { [name]: () => null }])),
    AgentsAreaMenuNav: { AgentsAreaMenuNav: (props) => { menu = props; return null; } },
    useActiveWorkspace: { useActiveWorkspace: () => ["w1"] },
    agentPresenceApi: { loadAgentPresence: async () => ({ items: [] }), removeAgentPresence: noop },
  }, { window: page.window, Event, setInterval: () => 0, clearInterval: noop });
  const view = await render(AgentsAreaWorkspace, { projects: [{ id: "w1", name: "Test" }] });
  return { shown: () => menu.activeKey, select: (key) => act(async () => menu.onSelectLocal(key)), close: () => act(() => view.unmount()) };
}

test("the chosen Agents page stays in the address and survives a reload, also after a link to one item", async () => {
  for (const [search, first] of [["?area=agents&workspace_id=w1", "clients"], ["?area=agents&workspace_id=w1&board_message_id=m1", "board"]]) {
    const page = browser(search);
    const before = await openAgents(page);
    assert.equal(before.shown(), first);
    await before.select("policy");
    assert.equal(page.search(), "?area=agents&workspace_id=w1&agents_view=policy");
    assert.equal(page.entries.length, 1, "no extra history entry");
    before.close();
    const reloaded = await openAgents(page);
    assert.equal(reloaded.shown(), "policy");
    reloaded.close();
  }
});

test("the Agents pages remove a builder page from the address, which a member's old link still names", async () => {
  const page = browser("?area=agents&tab=skills&workspace_id=w1");
  const agents = await openAgents(page);
  assert.equal(agents.shown(), "clients");
  assert.equal(page.search(), "?area=agents&workspace_id=w1");
  agents.close();
});

const CHAT_STATE = { newThread: false, selectedSession: { id: "s1", title: "First" }, selectedMessages: [], activeThreadGroups: [],
  archivedThreads: [], archivedThreadCount: 0, projects: [{ id: "w1", name: "Test" }], agentOptions: [], currentUser: { roles: [] } };

async function openChat(search, respond) {
  const page = browser(search);
  const calls = [];
  globalThis.window = page.window;
  globalThis.fetch = async (url) => {
    calls.push(String(url));
    await respond?.(calls.length);
    return { ok: true, status: 200, json: async () => CHAT_STATE };
  };
  const setters = ["setChatState", "setSelectedProjectId", "setSelectedRuntimeTargetId", "setSelectedThinkingLevel",
    "setSelectedAgentGroupId", "setSelectedAgentId", "setSelectedModeKey", "setRoutingOverridesEnabled", "setRenameValue", "setError",
    "setLoading", "setSending", "setPendingPrompt", "setRenameOpen", "setSidebarOpen", "setStatsOpen", "setTaskErrorOpen",
    "setTraceOpen", "setTtsEnabled"];
  const args = { ...Object.fromEntries(setters.map((name) => [name, noop])), chatState: CHAT_STATE };
  const Probe = () => { useChatBootstrapState(args); return null; };
  const view = await render(Probe, {});
  await flush();
  return { ...page, calls, close: () => act(() => view.unmount()) };
}

test("Back to another area keeps the open chat; Back to a chat loads it", async () => {
  const app = await openChat("?session_id=s1");
  app.window.history.pushState(null, "", "/chat?area=work");
  app.window.history.pushState(null, "", "/chat?area=agents");
  app.calls.length = 0;
  await app.go(-1);
  assert.deepEqual(app.calls, []);
  await app.go(-1);
  await flush();
  assert.equal(app.calls.length, 1);
  assert.match(app.calls[0], /session_id=s1|sessions\/s1\/view/);
  assert.equal(app.search(), "?session_id=s1");
  app.close();
});

test("a chat that finishes loading after an area switch leaves the new address alone", async () => {
  let finish;
  const held = new Promise((resolve) => { finish = resolve; });
  const app = await openChat("?session_id=s1", (count) => (count > 1 ? held : undefined));
  await app.go(0);
  app.window.history.pushState(null, "", "/chat?area=work&work_view=runs");
  await act(async () => { finish(); });
  await flush();
  await flush();
  assert.equal(app.search(), "?area=work&work_view=runs");
  app.close();
});
