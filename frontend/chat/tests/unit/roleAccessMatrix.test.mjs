// Role matrix of the web app: which area, admin page and Work page each role reaches by menu, by link and after its
// role changes while the page is open. The server authorizes every request; these gates must agree with it.
import assert from "node:assert/strict";
import { test } from "node:test";
import { createElement } from "react";
import { areaForRole } from "../../src/chat/workspaceDestinations.ts";
import { isAdminTabRefVisible, listAdminAreaTabRefs, resolveAdminAreaTab } from "../../src/features/navigation/adminPanelAreas.ts";
import { act, flush, load, noop, render } from "./renderGuardHarness.mjs";

const ROLES = {
  member: [false, false, false],
  workspaceAdmin: [false, true, true],
  otherWorkspaceAdmin: [false, false, true],
  platformAdmin: [true, true, true],
};
const PLATFORM_PAGES = ["observabilityOverview", "observabilityHealth", "observabilityRuns", "observabilityDecisions",
  "observabilityAudit", "usage"];

test("the Operations menu lists for each role the pages the server answers", () => {
  const menu = ([isAdmin, active, any]) => listAdminAreaTabRefs("operations")
    .filter((ref) => isAdminTabRefVisible(ref, isAdmin, {}, active, any)).map((ref) => ref.id);
  assert.deepEqual(menu(ROLES.member), ["operationsLive"]);
  assert.deepEqual(menu(ROLES.otherWorkspaceAdmin), ["operationsLive", "complianceAudit"]);
  assert.deepEqual(menu(ROLES.workspaceAdmin), ["operationsLive", "operationsCosts", "complianceAudit"]);
  for (const page of PLATFORM_PAGES) assert.ok(menu(ROLES.platformAdmin).includes(page), page);
});

test("an Operations link opens for a non-admin only on a page that is not platform-only", () => {
  // Approvers get approvalDetail links without being platform admins.
  for (const page of ["approvalDetail", "operationsLive", "operationsCosts", "complianceAudit"]) {
    assert.equal(areaForRole("operations", false, page), "operations", page);
    assert.equal(resolveAdminAreaTab("operations", page, false), page);
  }
  for (const page of [...PLATFORM_PAGES, "users", "not-a-page", undefined]) {
    assert.equal(areaForRole("operations", false, page), "chat", String(page));
    assert.equal(areaForRole("operations", true, page), "operations", String(page));
  }
  assert.equal(resolveAdminAreaTab("operations", "usage", false), "operationsLive");
  assert.equal(areaForRole("workflows", false, "agents"), "agents");
});

test("the app shell passes the linked page to the area decision", async () => {
  const seen = [];
  const names = ["BootstrapUnavailable", "AreaRail", "CompactAreaMenu", "AgentsAreaWorkspace", "PageHelpDrawer",
    "AppContainerOverlays", "CodingWorkspaceEntry", "WorkAreaWorkspace", "SpecStudioPage", "SpecStudioRender",
    "PersonalSettingsWorkspace", "SetupGuidePage", "AdminReturnFrame"];
  const { AppContainerView } = load("chat/AppContainerView.tsx", {
    ...Object.fromEntries(names.map((name) => [name, { [name]: () => null }])),
    AdminAreaWorkspace: { AdminAreaWorkspace: ({ area, isAdmin }) => { seen.push(`${area}:${isAdmin}`); return null; } },
    ChatAppArea: { ChatAppArea: () => { seen.push("chat"); return null; } },
    CompanionHost: { CompanionHost: (props) => props.children },
    usePageHelp: { usePageHelp: () => [false, noop], useHelpPage: () => null },
    adminReturn: { currentAdminReturn: () => null },
    specStudioAddress: { specStudioAddress: () => null },
  });
  const props = (roles, tab) => ({
    chatState: { currentUser: { id: "u1", username: "u", roles }, projects: [{ id: "p1" }], selectedProjectId: "p1" },
    activeArea: "operations", adminPanelInitialTab: tab, activeBranding: { app_name: "App" }, setActiveArea: noop, loadState: noop,
  });
  const view = await render(AppContainerView, props(["member"], "approvalDetail"));
  await act(async () => view.update(createElement(AppContainerView, props(["member"], "observabilityAudit"))));
  await act(async () => view.update(createElement(AppContainerView, props(["admin"], "observabilityAudit"))));
  assert.deepEqual(seen, ["operations:false", "chat", "operations:true"]);
});

test("a platform-only page neither opens from inside the panel nor survives a lost admin role", async () => {
  const tabs = [];
  let core;
  const { useAdminPanelCore } = load("admin/hooks/useAdminPanelContainerCore.ts", {
    adminAgentFormsArgs: { adminAgentFormsArgs: () => ({}) },
    useAdminAgentForms: { useAdminAgentForms: () => ({}) },
    useAdminPanelContainerControllers: {}, useAdminPanelContainerDerived: {}, useAdminPanelContainerEffects: {},
    useAdminPanelContainerSlices: { useAdminPanelContainerSlices: () => ({ agentState: {}, connectorCoreState: {} }) },
    adminPanelHelpers: {}, areaNavigation: { writeAreaTabToUrl: noop },
  });
  const Probe = ({ isAdmin }) => {
    core = useAdminPanelCore("knowledge", "knowledgeLibrary", isAdmin);
    tabs.push(`${isAdmin}:${core.tab}`);
    return null;
  };
  const view = await render(Probe, { isAdmin: false });
  await act(async () => core.setTab("knowledgePackages"));
  assert.equal(core.tab, "knowledgeLibrary");
  await act(async () => core.setTab("knowledgeSources"));
  assert.equal(core.tab, "knowledgeSources", "a member's own page still opens");
  await act(async () => view.update(createElement(Probe, { isAdmin: true })));
  await act(async () => core.setTab("knowledgePackages"));
  assert.equal(core.tab, "knowledgePackages");
  await act(async () => view.update(createElement(Probe, { isAdmin: false })));
  assert.ok(!tabs.includes("false:knowledgePackages"), "not even for one render");
});

function workspaceAdminHarness(answer) {
  const calls = [];
  const { useWorkspaceAdmin } = load("admin/components/operations/useWorkspaceAdmin.ts", {
    useActiveWorkspace: { useActiveWorkspace: (projects) => [projects[0]?.id ?? ""] },
  }, { fetch: (url) => { calls.push(url); return answer(url, calls.length); } });
  const seen = [];
  const Probe = ({ isAdmin = false, workspace, userId = "u1" }) => {
    const allowed = useWorkspaceAdmin(isAdmin, [{ id: workspace }], true, userId);
    seen.push(`${userId}:${workspace}:${isAdmin}:${allowed}`);
    return String(allowed);
  };
  return { calls, seen, Probe };
}

test("Workspace admin rights never carry over to another Workspace, user or a lost platform role", async () => {
  const { seen, Probe } = workspaceAdminHarness((url) => Promise.resolve({ ok: url.endsWith("=owned") }));
  const view = await render(Probe, { workspace: "owned" });
  assert.equal(view.toJSON(), "true");
  const show = async (props) => { await act(async () => view.update(createElement(Probe, props))); await flush(); };
  await show({ workspace: "other" });
  assert.ok(!seen.includes("u1:other:false:true"));
  await show({ workspace: "other", isAdmin: true });
  assert.equal(view.toJSON(), "true");
  await show({ workspace: "other" });
  assert.ok(!seen.includes("u1:other:false:true"));
  await show({ workspace: "owned" });
  const before = seen.length;
  await show({ workspace: "owned", userId: "u2" });
  assert.equal(seen[before], "u2:owned:false:false", "another user waits for its own answer");
});

test("a changed Workspace role is read again when the area reopens", async () => {
  const { calls, Probe } = workspaceAdminHarness((_url, count) => Promise.resolve({ ok: count > 1 }));
  const first = await render(Probe, { workspace: "w1" });
  assert.equal(first.toJSON(), "false");
  act(() => first.unmount());
  const second = await render(Probe, { workspace: "w1" });
  assert.equal(second.toJSON(), "true");
  assert.equal(calls.length, 2);
});

for (const page of ["intake", "writeback"]) test(`a Work reader never sees the manager page ${page}, by link, by action or after losing the Work role`, async () => {
  let nav;
  const seen = [];
  const { useWorkAreaNavigation } = load("chat/work/useWorkAreaState.ts", {
    useWorkAreaData: { useWorkAreaData: () => ({ refresh: noop }) },
    usePluginSlots: { usePluginSlots: () => ({ entries: [] }) }, pluginUiApi: {}, pluginUiModel: { pagesOfArea: () => [] },
    workNavRedirects: {
      workLocation: () => ({ nav: page, itemsMode: "board", plansTab: "all" }), writeWorkView: noop,
      readPluginPage: () => null, writePluginPage: noop,
    },
    workSidebarPreference: { readSidebarCollapsedPreference: () => false }, useMyWork: {}, myWorkModel: {},
    useWorkDetailSelection: {}, useFullWorkItem: {}, workDetailLink: {}, workFilterOptions: {}, workPeople: {},
    workUtils: { EMPTY_WORK_FILTERS: {} }, workspaceSettingsLink: {},
  }, { window: { location: { search: "" } } });
  const Probe = ({ canManage }) => {
    nav = useWorkAreaNavigation("w1", canManage, noop);
    seen.push(`${canManage}:${nav.activeNav}`);
    return null;
  };
  const view = await render(Probe, { canManage: true });
  assert.equal(nav.activeNav, page);
  await act(async () => view.update(createElement(Probe, { canManage: false })));
  assert.equal(nav.activeNav, "board");
  await act(async () => nav.handleEmptyAction("openSyncSettings"));
  assert.equal(nav.activeNav, "board");
  await act(async () => nav.setActiveNav("runs"));
  assert.equal(nav.activeNav, "runs");
  const linked = await render(Probe, { canManage: false });
  assert.equal(nav.activeNav, "board");
  assert.ok(!seen.includes(`false:${page}`) && !seen.includes("false:intake"));
  act(() => { view.unmount(); linked.unmount(); });
});
