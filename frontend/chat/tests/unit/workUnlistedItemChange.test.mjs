// An open Work Item outside the loaded list, closed or moved from its detail: it is read again and shows its new state,
// while the detail stays mounted with the result it reports.
import assert from "node:assert/strict";
import { test } from "node:test";
import { createElement, useEffect } from "react";
import { settle } from "./mobileRoleHarness.mjs";
import { act, box, load, noop, render, text } from "./renderGuardHarness.mjs";

const Null = () => null;
const FAR = { id: "far", project_id: "p1", title: "Unlisted item", source_key: "FAR-1", source_type: "platform", work_state: "development",
  sync_state: "unchanged", labels: [], fix_versions: [], components: [], linked_issues: [], source_fields: {} };
const WORKFLOW = { id: "wf-1", name: "Delivery", project_id: "p1", is_active: true, is_default: true, mappings: {}, sync_policy: {},
  states: [{ key: "development", label: "Development" }, { key: "review", label: "Review" }, { key: "done", label: "Done" }] };
const MY_WORK = { state: { kind: "unavailable" }, scope: "all", scopeChosen: false, changing: false, setScope: noop };
const PLUGIN_SLOTS = { entries: [] };

function fakeWindow() {
  const location = {};
  const go = (href) => {
    const url = new URL(href, "https://octryx.example");
    Object.assign(location, { href: url.href, search: url.search, pathname: url.pathname, origin: url.origin });
  };
  go("/chat?area=work&work_view=board&workspace_id=p1&work_item_id=far");
  return { location, history: { state: null, replaceState: (_state, _title, url) => go(url) },
    localStorage: { getItem: () => null, setItem: noop, removeItem: noop },
    addEventListener: noop, removeEventListener: noop, dispatchEvent: () => true };
}

async function openFarItem() {
  // `hold`: a promise the next read of the item waits for; `denied`: the next reads fail.
  const server = { state: "development", reads: 0, hold: null, denied: false };
  // The loading state and the detail both use SidePanel; only the detail has header actions.
  const mounts = { loading: 0, detail: 0 };
  const SidePanel = (props) => {
    useEffect(() => { mounts[props.headerActions ? "detail" : "loading"] += 1; }, []);
    return createElement("div", null, props.headerActions, props.children);
  };
  const stubs = {
    workApi: { loadWorkItems: async () => [], loadWorkflows: async () => [WORKFLOW], loadWorkItemLifecycle: async () => null },
    workIntakeApi: { loadIntakeOverview: async () => ({ intakes: [] }) },
    workPlanListApi: { loadWorkItem: async () => {
      server.reads += 1;
      await server.hold;
      if (server.denied) throw new Error("Work Item is outside your workspace access");
      return { ...FAR, work_state: server.state };
    } },
    workChangePlanApi: { loadWorkItemChangeUnits: async () => [] },
    workTransitionApi: {
      previewWorkTransition: async ({ toState }) => ({ preview: { valid: true, from_state: server.state, to_state: toState,
        conflict: { has_conflict: false }, source_sync_preview: { will_mutate_source: false, effects: [] } } }),
      applyWorkTransition: async ({ toState }) => { server.state = toState; return { work_state: toState, preview: null }; },
    },
    useMyWork: { useMyWork: () => MY_WORK }, usePluginSlots: { usePluginSlots: () => PLUGIN_SLOTS }, pluginUiApi: { desktopFetch: noop },
    SidePanel: { SidePanel },
    ActionMenu: { ActionMenu: ({ items }) => items.map((entry) => createElement("button", { key: entry.testId, type: "button",
      "data-testid": entry.testId, onClick: entry.onSelect }, entry.label)) },
    useConfirmAction: { useConfirmAction: () => ({ ask: (request) => { void request.run(""); }, dialog: null }) },
    WorkChangePlans: { WorkChangePlans: Null }, WorkItemRuns: { WorkItemRuns: Null }, WorkItemRunStart: { WorkItemRunStart: Null },
    WorkItemAnalysis: { WorkItemAnalysis: Null }, WorkReviewerRecommendations: { WorkReviewerRecommendations: Null },
    PageHeader: { PageHeader: box("header") }, AreaTitle: { AreaTitle: Null }, WorkAreaNav: { WorkAreaNav: Null },
    WorkMyWork: { WorkMyWorkPanel: Null, WorkScopeSwitch: Null }, WorkProblemsLine: { WorkProblemsLine: Null },
    WorkJiraWriteback: { WorkJiraWriteback: Null }, WorkPlansPage: { WorkPlansPage: Null }, WorkRunsPage: { WorkRunsPage: Null },
    WorkEpicsPage: { WorkEpicsPage: Null }, WorkFlowsPage: { WorkFlowsPage: Null }, WorkIntakePage: { WorkIntakePage: Null },
    WorkPluginPage: { WorkPluginPage: Null }, WorkOutcome: { WorkspaceOutcomeSection: Null }, WorkTrends: { WorkspaceTrendsSection: Null },
  };
  const { WorkAreaWorkspace } = load("chat/work/WorkAreaWorkspace.tsx", stubs, {
    window: fakeWindow(), CustomEvent: class { constructor(type, init) { this.type = type; this.detail = init?.detail; } },
    document: { getElementById: () => null, addEventListener: noop, removeEventListener: noop, activeElement: null,
      querySelector: () => null, querySelectorAll: () => [] },
    fetch: async (url) => {
      assert.match(String(url), /\/work-items\/far\/close$/);
      server.state = "done";
      return { ok: true, status: 200, statusText: "", json: async () => ({ closed: true, mode: "local_only", work_state: "done" }) };
    },
  });
  const view = await render(WorkAreaWorkspace, { projects: [{ id: "p1", name: "Alpha" }] });
  await settle();
  const byTestId = (id) => view.root.findAll((node) => typeof node.type === "string" && node.props["data-testid"] === id);
  const button = (label) => view.root.find((node) => node.type === "button" && text(node) === label);
  const press = async (node) => { await act(async () => { node.props.onClick(); }); await settle(); };
  return { view, server, byTestId, button, press, mounts: () => mounts, state: () => text(byTestId("work-detail-state")[0]) };
}

test("closing an unlisted item reads it again and shows it closed; the result stays on screen meanwhile", async () => {
  const work = await openFarItem();
  assert.equal(work.server.reads, 1);
  assert.match(work.state(), /Development/);
  let release;
  work.server.hold = new Promise((resolve) => { release = resolve; });
  await work.press(work.byTestId("work-item-close")[0]);
  assert.equal(work.server.reads, 2, "the item is read again");
  assert.match(text(work.byTestId("work-item-close-result")[0]), /FAR-1 closed\./);
  await act(async () => { release(); });
  await settle();
  assert.match(work.state(), /Done/);
  assert.match(text(work.byTestId("work-item-close-result")[0]), /FAR-1 closed\./);
  assert.equal(work.byTestId("work-item-close").length, 0, "a closed item is not closed again");
  assert.equal(text(work.byTestId("work-item-start-workflow")[0]), "Move item");
  assert.deepEqual(work.mounts(), { loading: 1, detail: 1 }, "loading showed only on open; the detail was never remounted");
  act(() => work.view.unmount());
});

test("moving an unlisted item shows the new state and offers the old one as a target", async () => {
  const work = await openFarItem();
  await work.press(work.byTestId("work-item-start-workflow")[0]);
  const target = () => work.view.root.find((node) => node.type === "select" && node.props["aria-label"] === "Target state");
  const offered = () => target().findAllByType("option").map((option) => option.props.value).filter(Boolean);
  assert.deepEqual(offered(), ["review", "done"]);
  await act(async () => { target().props.onChange({ target: { value: "review" } }); });
  await work.press(work.button("Preview"));
  await work.press(work.button("Apply in Octryx"));
  assert.equal(work.server.reads, 2);
  assert.match(work.state(), /Review/);
  assert.deepEqual(offered(), ["development", "done"]);
  assert.match(text(work.byTestId("transition-result")[0]), /Moved to Review\./);
  assert.deepEqual(work.mounts(), { loading: 1, detail: 1 });
  act(() => work.view.unmount());
});

test("an item that can no longer be read after the change is not left on screen", async () => {
  const work = await openFarItem();
  work.server.denied = true;
  await work.press(work.byTestId("work-item-close")[0]);
  assert.equal(work.byTestId("work-detail-state").length, 0);
  assert.match(text(work.view.root), /could not be opened: Work Item is outside your workspace access/);
  act(() => work.view.unmount());
});
