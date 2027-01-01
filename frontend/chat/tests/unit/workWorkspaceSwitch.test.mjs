// Run: node --import ./tests/unit/register-ts.mjs --test tests/unit/workWorkspaceSwitch.test.mjs
//
// Switching the Workspace while the Work area is open: the list, its error and the open item always belong to the
// Workspace on screen. The real area, hooks and switch run; only the APIs and unrelated pages are replaced.
import assert from "node:assert/strict";
import { test } from "node:test";
import { createElement, useState } from "react";
import { settle } from "./mobileRoleHarness.mjs";
import { act, box, load, noop, render, text } from "./renderGuardHarness.mjs";

const PROJECTS = [{ id: "p1", name: "Alpha" }, { id: "p2", name: "Beta" }];
const item = (id, title) => ({
  id, title, source_key: id.toUpperCase(), source_type: "platform", source_status: "Open", work_state: "planning",
  sync_state: "imported", labels: [], fix_versions: [], components: [], linked_issues: [], source_fields: {},
});
const ALPHA = item("a1", "Alpha item");
const BETA = item("b1", "Beta item");
const FAR = item("far", "Unlisted item");

function deferred() {
  let resolve;
  let reject;
  const promise = new Promise((done, fail) => { resolve = done; reject = fail; });
  return { promise, resolve, reject };
}

function fakeWindow(search) {
  const listeners = new Map();
  const location = {};
  const go = (href) => {
    const url = new URL(href, "https://octryx.example");
    Object.assign(location, { href: url.href, search: url.search, pathname: url.pathname, origin: url.origin });
  };
  go(`/chat${search}`);
  return {
    location, history: { state: null, replaceState: (_state, _title, url) => go(url) },
    localStorage: { getItem: () => null, setItem: noop, removeItem: noop },
    addEventListener: (name, fn) => listeners.set(name, [...(listeners.get(name) ?? []), fn]),
    removeEventListener: (name, fn) => listeners.set(name, (listeners.get(name) ?? []).filter((entry) => entry !== fn)),
    dispatchEvent: (event) => { (listeners.get(event.type) ?? []).forEach((fn) => fn(event)); return true; },
  };
}

class FakeCustomEvent {
  constructor(type, init) {
    this.type = type;
    this.detail = init?.detail;
  }
}

const Null = () => null;
const MY_WORK = { state: { kind: "unavailable" }, scope: "all", scopeChosen: false, changing: false, setScope: noop };
const PLUGIN_SLOTS = { entries: [] };

function ScopeProbe({ workspaceId }) {
  const [mountedIn] = useState(workspaceId);
  return createElement("span", { "data-mounted-in": mountedIn }, workspaceId);
}

async function openWork({ page = "board", search = "", loadWorkItems, projects = PROJECTS, initial = "p1" }) {
  const window = fakeWindow(`?area=work&work_view=${page}&workspace_id=${initial}${search}`);
  const globals = { window, Event, CustomEvent: FakeCustomEvent };
  const asked = [];
  const seen = {};
  const stubs = {
    workApi: {
      loadWorkItems: (_limit, workspaceId) => { asked.push(workspaceId); return loadWorkItems(workspaceId); },
      loadWorkflows: async () => [],
    },
    workIntakeApi: { loadIntakeOverview: async () => ({ intakes: [] }) },
    workPlanListApi: { loadWorkItem: async (id) => [ALPHA, BETA, FAR].find((entry) => entry.id === id) },
    useMyWork: { useMyWork: () => MY_WORK },
    usePluginSlots: { usePluginSlots: () => PLUGIN_SLOTS },
    pluginUiApi: { desktopFetch: noop },
    WorkItemDetailPanel: { WorkItemDetailPanel: (props) => {
      seen.detail = props;
      return createElement("div", { "data-testid": "detail", "data-mode": props.mode ?? "panel" }, `Open: ${props.item.id}`);
    } },
    PageHeader: { PageHeader: box("header") }, AreaTitle: { AreaTitle: Null }, WorkAreaNav: { WorkAreaNav: Null },
    WorkFilters: { WorkFiltersBar: Null }, WorkMyWork: { WorkMyWorkPanel: Null, WorkScopeSwitch: Null },
    WorkProblemsLine: { WorkProblemsLine: Null }, WorkJiraWriteback: { WorkJiraWriteback: Null },
    WorkPlansPage: { WorkPlansPage: Null }, WorkRunsPage: { WorkRunsPage: Null }, WorkEpicsPage: { WorkEpicsPage: Null },
    WorkFlowsPage: { WorkFlowsPage: ScopeProbe }, WorkIntakePage: { WorkIntakePage: ScopeProbe }, WorkPluginPage: { WorkPluginPage: Null },
    WorkOutcome: { WorkspaceOutcomeSection: Null }, WorkTrends: { WorkspaceTrendsSection: Null },
  };
  const { WorkAreaWorkspace } = load("chat/work/WorkAreaWorkspace.tsx", stubs, globals);
  const { storeWorkspacePreference } = load("features/workspace/activeWorkspace.ts", {}, globals);
  const view = await render(WorkAreaWorkspace, { projects });
  await settle();
  return {
    view, asked, seen,
    params: () => new URLSearchParams(window.location.search),
    details: () => view.root.findAll((node) => node.type === "div" && node.props["data-testid"] === "detail"),
    list: () => view.root.find((node) => node.type === "div" && node.props.className === "work-area__content-grid"),
    setProjects: async (next) => {
      await act(async () => { view.update(createElement(WorkAreaWorkspace, { projects: next })); });
      await settle();
    },
    openCard: async (title) => {
      const card = view.root.find((node) => node.type === "button" && node.props.className === "work-card"
        && text(node).includes(title));
      await act(async () => { card.props.onClick(); });
      await settle();
    },
    switchTo: async (id) => { await act(async () => { storeWorkspacePreference(id); }); await settle(); },
    close: () => act(() => view.unmount()),
  };
}

const listOf = async (workspaceId) => ({ p1: [ALPHA], p2: [BETA] })[workspaceId] ?? [];

function assertOnlyBeta(work) {
  assert.match(text(work.view.root), /Beta item/);
  assert.doesNotMatch(text(work.view.root), /Alpha item/);
}

for (const [name, answerLate] of [
  ["answer", (late) => late.resolve([ALPHA])],
  ["failure", (late) => late.reject(new Error("Alpha is down"))],
]) {
  test(`a late ${name} for the previous Workspace never reaches the chosen one`, async () => {
    const loads = { p1: deferred(), p2: deferred() };
    const work = await openWork({ loadWorkItems: (workspaceId) => loads[workspaceId].promise });
    await work.switchTo("p2");
    assert.deepEqual(work.asked, ["p1", "p2"]);
    await act(async () => { loads.p2.resolve([BETA]); });
    await settle();
    assertOnlyBeta(work);
    await act(async () => { answerLate(loads.p1); });
    await settle();
    assertOnlyBeta(work);
    assert.doesNotMatch(text(work.view.root), /Alpha is down/);
    work.close();
  });
}

test("the previous Workspace's answer does not end the loading of the chosen one", async () => {
  const loads = { p1: deferred(), p2: deferred() };
  const work = await openWork({ loadWorkItems: (workspaceId) => loads[workspaceId].promise });
  await work.switchTo("p2");
  await act(async () => { loads.p1.resolve([ALPHA]); });
  await settle();
  assert.doesNotMatch(text(work.view.root), /Alpha item/);
  assert.match(text(work.view.root), /Loading work items/);
  await act(async () => { loads.p2.resolve([BETA]); });
  await settle();
  assertOnlyBeta(work);
  work.close();
});

test("an action of the previous Workspace that finishes after the switch neither reloads nor reopens its items", async () => {
  const work = await openWork({ loadWorkItems: listOf });
  await work.openCard("Alpha item");
  const { onItemChanged, onSelectPlan } = work.seen.detail;
  await act(async () => { onSelectPlan("plan-1"); });
  assert.equal(work.params().get("change_plan_id"), "plan-1", "a plan of the open item can be selected");
  await work.switchTo("p2");
  await act(async () => { onItemChanged(); onSelectPlan("plan-2"); });
  await settle();
  assertClosedOnBeta(work);
  assert.deepEqual(work.asked, ["p1", "p2"]);
  work.close();
});

function assertClosedOnBeta(work) {
  assert.equal(work.details().length, 0, "the previous Workspace's item is closed");
  assert.equal(work.list().props.hidden, undefined, "the list is visible");
  assertOnlyBeta(work);
  for (const name of ["work_item_id", "change_plan_id", "work_item_view"]) assert.equal(work.params().get(name), null, name);
  assert.equal(work.params().get("workspace_id"), "p2");
}

test("switching the Workspace closes the item open in the side panel", async () => {
  const work = await openWork({ loadWorkItems: listOf });
  await work.openCard("Alpha item");
  assert.equal(work.details()[0].props["data-mode"], "panel");
  assert.equal(work.params().get("work_item_id"), "a1");
  await work.switchTo("p2");
  assertClosedOnBeta(work);
  await work.openCard("Beta item");
  assert.equal(text(work.details()[0]), "Open: b1", "an item of the chosen Workspace opens as before");
  work.close();
});

test("switching the Workspace closes the item open as a page and shows the list", async () => {
  const work = await openWork({ loadWorkItems: listOf, search: "&work_item_id=a1&change_plan_id=plan-1&work_item_view=page" });
  assert.equal(work.details()[0].props["data-mode"], "page", "the link opened the item as a page");
  assert.equal(work.list().props.hidden, true);
  await work.switchTo("p2");
  assertClosedOnBeta(work);
  work.close();
});

test("a link to an unlisted item stays open while the Workspaces are still loading", async () => {
  const work = await openWork({ loadWorkItems: listOf, projects: [], search: "&work_item_id=far&change_plan_id=plan-1" });
  await work.setProjects(PROJECTS);
  assert.equal(text(work.details()[0]), "Open: far");
  assert.equal(work.params().get("work_item_id"), "far");
  assert.equal(work.params().get("change_plan_id"), "plan-1");
  await work.switchTo("p2");
  assertClosedOnBeta(work);
  work.close();
});

test("a link opened in Global closes when a specific Workspace is selected", async () => {
  const work = await openWork({ loadWorkItems: listOf, initial: "", search: "&work_item_id=far&change_plan_id=plan-1" });
  assert.equal(text(work.details()[0]), "Open: far");
  await work.switchTo("p2");
  assertClosedOnBeta(work);
  work.close();
});

for (const page of ["flows", "intake"]) {
  test(page + " resets pending local actions when the workspace changes", async () => {
    const work = await openWork({ page, loadWorkItems: listOf, search: page === "flows" ? "&flow_id=f1&run_id=r1" : "" });
    const scope = () => work.view.root.find((node) => node.props["data-mounted-in"]).props["data-mounted-in"];
    assert.equal(scope(), "p1");
    if (page === "flows") assert.equal(work.params().get("flow_id"), "f1");
    await work.switchTo("p2");
    assert.equal(scope(), "p2");
    assert.equal(work.params().get("flow_id"), null);
    assert.equal(work.params().get("run_id"), null);
    work.close();
  });
}
