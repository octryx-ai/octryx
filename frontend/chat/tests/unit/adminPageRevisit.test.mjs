// Run: node --import ./tests/unit/register-ts.mjs --test tests/unit/adminPageRevisit.test.mjs
// Workflows, Agents and Skills when the app navigates to the page that is already open: the address decides what is
// shown, and unsaved workflow edits hold the header, the menus and the browser's Back until the user confirms.
import assert from "node:assert/strict";
import { test } from "node:test";
import { createElement as h, useState } from "react";
import TestRenderer from "react-test-renderer";

import { adminPanelArea } from "../../src/chat/workspaceDestinations.ts";
import { act, byId, loadModule, noop, text, tick } from "./adminDigestRenderHarness.mjs";

const ADMIN = "admin/components/";
const FLOWS = { flows: [
  { flow_id: "fa", key: "flow-a", title: "Flow A", status: "published", is_active: true },
  { flow_id: "fb", key: "flow-b", title: "Flow B", status: "published", is_active: true },
] };
const readJson = async () => FLOWS;

function browser(search) {
  const events = new EventTarget();
  const entries = [`https://octryx.test/chat${search}`];
  let at = 0;
  const step = (by) => { at += by; window.dispatchEvent(new Event("popstate")); };
  const window = {
    get location() { return new URL(entries[at]); },
    history: {
      state: null,
      pushState(_state, _title, href) { entries.splice(at + 1); entries.push(new URL(href, entries[at]).toString()); at += 1; },
      replaceState(_state, _title, href) { entries[at] = new URL(href, entries[at]).toString(); },
      back: () => step(-1),
    },
    localStorage: { getItem: () => null, setItem: noop, removeItem: noop },
    addEventListener: (...args) => events.addEventListener(...args),
    removeEventListener: (...args) => events.removeEventListener(...args),
    dispatchEvent: (event) => events.dispatchEvent(event),
    setTimeout, clearTimeout,
  };
  return { window, entries, step, param: (name) => window.location.searchParams.get(name) };
}

function Editor({ flowId, onDirtyChange }) {
  const [draft, setDraft] = useState("");
  return h("div", { "data-testid": "editor", "data-flow": flowId }, draft,
    h("button", { "data-testid": "edit", onClick: () => { setDraft("my edits"); onDirtyChange(true); } }));
}

// The real address state, navigation, panel tab and Workflows page, wired as AppContainer and the admin panel wire them.
async function openWorkflows(search) {
  const page = browser(search);
  const globals = { window: page.window, Event };
  const navigation = loadModule("features/navigation/adminNavigation.ts", { globals });
  const shared = { "/adminNavigation": navigation, "/leaveGuard": loadModule("features/navigation/leaveGuard.ts", { globals }) };
  const { useAreaNavigationState } = loadModule("chat/useAreaNavigationState.ts", { globals, stubs: shared });
  const { appAreaNavigation } = loadModule("chat/appAreaNavigation.ts", { globals, stubs: shared });
  const { useAdminPanelCore } = loadModule("admin/hooks/useAdminPanelContainerCore.ts", { globals, stubs: {
    "/adminAgentFormsArgs": { adminAgentFormsArgs: () => ({}) }, "/useAdminAgentForms": { useAdminAgentForms: () => ({}) },
    "/useAdminPanelContainerControllers": {}, "/useAdminPanelContainerDerived": {}, "/useAdminPanelContainerEffects": {},
    "/useAdminPanelContainerSlices": { useAdminPanelContainerSlices: () => ({ agentState: {}, connectorCoreState: {} }) },
    "/adminPanelHelpers": {},
  } });
  const { WorkflowsPage } = loadModule(`${ADMIN}agentsWorkflows/workflows/WorkflowsPage.tsx`, { globals,
    stubs: { ...shared, "/PhasedWorkflowEditor": { PhasedWorkflowEditor: Editor } } });
  const views = { workflowList: "list", workflowDesigner: "designer", workflowChecks: "checks" };
  const app = { ...page };
  function Panel({ area, tab, visit }) {
    const core = useAdminPanelCore(area, tab, true, visit);
    return h(navigation.AdminNavigationContext.Provider, { value: { openAdminTab: core.setTab, visit: core.openedVisit } },
      views[core.tab] ? h(WorkflowsPage, { key: core.tab, view: views[core.tab], readJson }) : null);
  }
  function App() {
    const { navigation: shown, setNavigation } = useAreaNavigationState();
    app.area = shown.area;
    app.actions = appAreaNavigation({ activeArea: shown.area, setNavigation, setProfileDropdownOpen: noop, setSidebarOpen: noop });
    const area = adminPanelArea(shown.area, shown.tab, true);
    return area ? h(Panel, { key: area, ...shown, area }) : null;
  }
  let view;
  await act(async () => { view = TestRenderer.create(h(App)); });
  await tick();
  const run = async (action) => { await act(async () => { action(); }); await tick(); };
  app.find = (id) => byId(view.root, id)[0];
  app.flow = () => app.find("editor")?.props["data-flow"] ?? null;
  app.header = () => run(() => app.actions.openSettingsTab("workflowList"));
  app.openRow = (key) => run(() => app.find(`workflow-row-${key}`).props.onClick({}));
  app.go = (by) => run(() => page.step(by));
  app.edit = () => run(() => app.find("edit").props.onClick());
  app.dialog = () => view.root.findAll((node) => node.props.role === "alertdialog" && typeof node.type === "string")[0];
  app.press = (label) => run(() => app.dialog().find((node) => node.type === "button" && text(node) === label).props.onClick());
  app.close = () => act(() => view.unmount());
  return app;
}

function assertHeld(app, flow) {
  assert.match(text(app.dialog()), /Leave this workflow\?/);
  assert.equal(app.flow(), flow, "the editor stays");
  assert.match(text(app.find("editor")), /my edits/, "with its draft");
  assert.equal(app.param("phased"), flow, "and its address");
}

test("Back and Forward between two workflows open the one the address names", async () => {
  const app = await openWorkflows("?area=workflows&tab=workflowList");
  await app.openRow("flow-a");
  await app.header();
  assert.equal(app.flow(), null);
  await app.openRow("flow-b");
  assert.equal(app.flow(), "fb");
  await app.go(-1);
  assert.deepEqual([app.param("phased"), app.flow()], ["fa", "fa"]);
  await app.go(1);
  assert.deepEqual([app.param("phased"), app.flow()], ["fb", "fb"]);
  app.close();
});

test("the header link shows the list after a list link that opened a workflow", async () => {
  const app = await openWorkflows("?area=workflows&tab=workflowList&phased=fa");
  assert.equal(app.flow(), "fa");
  await app.header();
  assert.deepEqual([app.param("phased"), app.flow()], [null, null]);
  assert.ok(app.find("workflow-row-flow-a"));
  app.close();
});

test("the header link waits for unsaved edits, and stays guarded after Cancel", async () => {
  for (const tab of ["workflowDesigner", "workflowList"]) {
    const app = await openWorkflows(`?area=workflows&tab=${tab}&phased=fa`);
    await app.edit();
    await app.header();
    assertHeld(app, "fa");
    assert.equal(app.entries.length, 1, "a held navigation adds no history entry");
    await app.press("Cancel");
    assert.equal(app.dialog(), undefined);
    await app.header();
    assertHeld(app, "fa");
    await app.press("Discard edits");
    assert.equal(app.flow(), null);
    assert.ok(app.find("workflow-row-flow-a"));
    await app.go(-1);
    assert.equal(app.flow(), "fa");
    assert.equal(app.dialog(), undefined, "nothing is unsaved any more");
    app.close();
  }
});

test("Back out of Workflows waits for unsaved edits and then opens the page it was going to", async () => {
  const app = await openWorkflows("?area=work&work_view=runs");
  await app.header();
  await app.openRow("flow-a");
  await app.edit();
  await app.go(-1);
  assertHeld(app, "fa");
  assert.equal(app.area, "workflows");
  await app.press("Cancel");
  await app.go(-1);
  assertHeld(app, "fa");
  assert.equal(app.entries.length, 2, "cancelling leaves the history as it was");
  await app.press("Discard edits");
  assert.equal(app.area, "work");
  assert.equal(app.window.location.search, "?area=work&work_view=runs");
  app.close();
});

test("the held page goes back to the address it has now, and another popstate listener never sees the step", async () => {
  const page = browser("?area=workflows&workspace_id=w1");
  const { holdNavigation, holdHistoryStep, whenMayLeave } = loadModule("features/navigation/leaveGuard.ts",
    { globals: { window: page.window, Event } });
  const seen = [];
  const asked = [];
  page.window.addEventListener("popstate", holdHistoryStep, true);
  page.window.addEventListener("popstate", () => seen.push(page.window.location.search));
  page.window.history.pushState(null, "", "/chat?area=workflows&phased=fa&workspace_id=w1");
  const release = holdNavigation((leave) => asked.push(leave));
  page.window.history.replaceState(null, "", "/chat?area=workflows&phased=fa&workspace_id=w2");
  page.window.dispatchEvent(new Event("octryx-active-workspace-change"));
  page.step(-1);
  assert.equal(page.window.location.search, "?area=workflows&phased=fa&workspace_id=w2");
  assert.deepEqual([seen, asked.length], [[], 1]);
  asked[0]();
  assert.deepEqual(seen, ["?area=workflows&workspace_id=w1"]);

  const ran = [];
  whenMayLeave(() => ran.push("held"));
  assert.deepEqual(ran, []);
  asked[1]();
  whenMayLeave(() => ran.push("again"));
  assert.deepEqual(ran, ["held"], "a page that stayed open is still guarded");
  release();
  whenMayLeave(() => ran.push("free"));
  assert.deepEqual(ran, ["held", "free"]);
});

// --- Agents and Skills ----------------------------------------------------------------------------------------------

const AGENTS = [{ id: "a-1", name: "Writer", isActive: true }, { id: "a-2", name: "Reader", isActive: true }];

async function openAgents(search, startSelected = null) {
  const page = browser(search);
  const globals = { window: page.window, Event };
  const navigation = loadModule("features/navigation/adminNavigation.ts", { globals });
  const { AdminAgentsTab } = loadModule(`${ADMIN}AdminAgentsTab.tsx`, { globals, stubs: {
    "/adminNavigation": navigation,
    "/AgentWorkspacePage": { AgentWorkspacePage: ({ agent }) => h("article", { "data-testid": "agent" }, agent.name) },
    "/AgentsOverviewPage": { AgentsOverviewPage: ({ ctx }) => h("button",
      { "data-testid": "agents-list", onClick: () => ctx.setSelectedAgentPanelId("a-1") }) },
    "/AgentFormPanel": { AgentFormPanel: () => null },
  } });
  // The selection lives above the page, as in the panel container.
  function Host({ visit }) {
    const [selected, select] = useState(startSelected);
    return h(navigation.AdminNavigationContext.Provider, { value: { openAdminTab: noop, visit } },
      h(AdminAgentsTab, { ctx: { panelAgents: AGENTS, projects: [], selectedAgentPanelId: selected, setSelectedAgentPanelId: select } }));
  }
  let visit = 0;
  let view;
  await act(async () => { view = TestRenderer.create(h(Host, { visit })); });
  await tick();
  return {
    page,
    shown: () => { const [agent] = byId(view.root, "agent"); return agent ? text(agent) : "list"; },
    openFirst: async () => { await act(async () => { byId(view.root, "agents-list")[0].props.onClick(); }); await tick(); },
    visit: async (next) => {
      page.window.history.pushState(null, "", `/chat${next}`);
      visit += 1;
      await act(async () => { view.update(h(Host, { visit })); });
      await tick();
    },
    close: () => act(() => view.unmount()),
  };
}

test("Agents opened again shows the list, or the agent the address names", async () => {
  const agents = await openAgents("?area=agents&tab=agents");
  await agents.openFirst();
  assert.deepEqual([agents.shown(), agents.page.param("agent_id")], ["Writer", "a-1"]);
  await agents.visit("?area=agents&tab=agents");
  assert.deepEqual([agents.shown(), agents.page.param("agent_id")], ["list", null]);
  await agents.openFirst();
  await agents.visit("?area=agents&tab=agents&agent_id=a-2");
  assert.deepEqual([agents.shown(), agents.page.param("agent_id")], ["Reader", "a-2"]);
  await agents.visit("?area=agents&tab=agents&agent_id=a-2");
  assert.equal(agents.shown(), "Reader");
  agents.close();
});

test("Agents opened from another page follows the address, not the agent that was open before", async () => {
  for (const [search, shown, id] of [["", "list", null], ["&agent_id=a-2", "Reader", "a-2"], ["&agent_id=a-1", "Writer", "a-1"]]) {
    const agents = await openAgents(`?area=agents&tab=agents${search}`, "a-1");
    assert.deepEqual([agents.shown(), agents.page.param("agent_id")], [shown, id]);
    agents.close();
  }
});

test("Skills opened again shows the catalog; an open editor keeps its text", async () => {
  let visit = 0;
  const parts = {};
  const part = (name) => ({ [name]: (props) => { parts[name] = props; return h("div", { "data-testid": name }); } });
  const { AdminSkillsTab } = loadModule(`${ADMIN}AdminSkillsTab.tsx`, { stubs: {
    "/adminNavigation": { useAdminNavigation: () => ({ openAdminTab: noop, visit }) },
    "/AdminHeaderSlot": { AdminHeaderActions: () => null }, "/ApprovalRuleBadge": { ApprovalRuleBadge: () => null },
    "/approvalRule/approvalRule": { useApprovalRule: () => null },
    ...Object.fromEntries(["SkillCatalogList", "SkillCategoriesTab", "SkillDetailPage", "SkillEditorPage", "SkillImportDrawer",
      "SkillReviewDrawer", "SkillSourcesTab", "SkillUpdateReview", "SkillUsageTab"].map((name) => [`/${name}`, part(name)])),
    "/skillCatalogApi": {
      loadSkills: async () => ({ items: [], counts: { published: 1, drafts: 0, in_review: 0, updates: 0 } }),
      loadCategories: async () => ({ tree: [] }),
    },
  } });
  let view;
  await act(async () => { view = TestRenderer.create(h(AdminSkillsTab)); });
  await tick();
  const shows = (name) => byId(view.root, name).length === 1;
  const reopen = async () => { visit += 1; await act(async () => { view.update(h(AdminSkillsTab)); }); await tick(); };
  await act(async () => { parts.SkillCatalogList.onOpen("s-1"); });
  await act(async () => { parts.SkillDetailPage.onOpenReview("s-1"); });
  assert.ok(shows("SkillDetailPage") && shows("SkillReviewDrawer"));
  await reopen();
  assert.ok(shows("SkillCatalogList") && !shows("SkillDetailPage") && !shows("SkillReviewDrawer"));
  await act(async () => { parts.SkillCatalogList.onNew(); });
  await reopen();
  assert.ok(shows("SkillEditorPage"), "unsaved text is not discarded");
  act(() => view.unmount());
});
