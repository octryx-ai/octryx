// Run: node --import ./tests/unit/register-ts.mjs --test tests/unit/areaSidebarPages.test.mjs
// A page chosen in the Work or Coding sidebar: the page help follows it, and its description is in the chosen language.
// The real areas, sidebars and help hook run; only the APIs and the page contents are replaced.
import assert from "node:assert/strict";
import { test } from "node:test";
import { createElement } from "react";

import { CODING_NAV_ITEMS, codingViewParam } from "../../src/chat/coding/codingNav.ts";
import { act, box, flush, load, noop, render, text } from "./renderGuardHarness.mjs";

const Null = () => null;

function browser(search, locale = "en") {
  const events = new EventTarget();
  let href = `https://octryx.test/chat${search}`;
  return {
    get location() { return new URL(href); },
    history: { state: null, replaceState: (_state, _title, next) => { href = new URL(next, href).toString(); } },
    localStorage: { getItem: (key) => (key === "octryx.locale" ? locale : null), setItem: noop, removeItem: noop },
    addEventListener: (...args) => events.addEventListener(...args),
    removeEventListener: (...args) => events.removeEventListener(...args),
    dispatchEvent: (event) => events.dispatchEvent(event),
    setTimeout, clearTimeout,
  };
}

const SHARED = {
  usePluginSlots: { usePluginSlots: () => ({ entries: [] }) }, pluginUiApi: { desktopFetch: noop }, AreaTitle: { AreaTitle: Null },
  useActiveWorkspace: { useActiveWorkspace: () => ["w1", noop] },
};

const codingArea = (globals) => load("chat/coding/CodingAreaWorkspace.tsx", {
  ...SHARED,
  codingApi: { loadCodingWorkspaceData: async () => ({ items: [], sessionCandidates: [], repositoryProfiles: [] }) },
  workCodingApi: {}, codingAgentStart: { startCodingAgent: noop }, CodingSessionDetail: { CodingSessionDetail: Null },
  CodingConfigurePages: { CodingConfigurePages: Null }, CodingSessionStartDialog: { CodingSessionStartDialog: Null },
  LoadingState: { LoadingState: box("loading") },
}, globals).CodingAreaWorkspace;

const workArea = (globals) => load("chat/work/WorkAreaWorkspace.tsx", {
  ...SHARED,
  workApi: { loadWorkItems: async () => [], loadWorkflows: async () => [] },
  workIntakeApi: { loadIntakeOverview: async () => ({ intakes: [] }) }, workPlanListApi: {},
  useMyWork: { useMyWork: () => ({ state: { kind: "unavailable" }, scope: "all", scopeChosen: false, changing: false, setScope: noop }) },
  WorkItemDetailPanel: { WorkItemDetailPanel: Null }, PageHeader: { PageHeader: box("header") },
  WorkFilters: { WorkFiltersBar: Null }, WorkMyWork: { WorkMyWorkPanel: Null, WorkScopeSwitch: Null },
  WorkProblemsLine: { WorkProblemsLine: Null }, WorkJiraWriteback: { WorkJiraWriteback: Null },
  WorkPlansPage: { WorkPlansPage: Null }, WorkRunsPage: { WorkRunsPage: Null }, WorkEpicsPage: { WorkEpicsPage: Null },
  WorkFlowsPage: { WorkFlowsPage: Null }, WorkIntakePage: { WorkIntakePage: Null }, WorkPluginPage: { WorkPluginPage: Null },
  WorkOutcome: { WorkspaceOutcomeSection: Null }, WorkTrends: { WorkspaceTrendsSection: Null },
}, globals).WorkAreaWorkspace;

const PROJECTS = [{ id: "w1", name: "Alpha" }];

for (const { area, openArea, start, entry, before, after } of [
  { area: "work", openArea: workArea, start: "work_view=board", entry: "work:flows", before: "board", after: "flows" },
  { area: "coding", openArea: codingArea, start: "coding_view=sessions", entry: "coding:repositories", before: "sessions", after: "repositories" },
]) {
  test(`the page help follows the ${area} sidebar`, async () => {
    const window = browser(`?area=${area}&${start}`);
    const globals = { window, Event, CustomEvent };
    const { useHelpPage } = load("help/usePageHelp.ts", {}, globals);
    const Area = openArea(globals);
    let helpPage;
    function Shell() {
      helpPage = useHelpPage(area);
      return createElement(Area, { projects: PROJECTS, canManageWork: true });
    }
    const view = await render(Shell, {});
    assert.equal(helpPage, before);
    const button = view.root.find((node) => node.type === "button" && node.props["data-entry"] === entry);
    await act(async () => button.props.onClick());
    await flush();
    assert.equal(helpPage, after);
    act(() => view.unmount());
  });
}

test("every Coding page describes itself in the chosen language", async () => {
  const purposeOf = async (item, locale) => {
    const window = browser(`?area=coding&coding_view=${codingViewParam(item.key)}`, locale);
    const view = await render(codingArea({ window, Event, CustomEvent }), { projects: PROJECTS });
    const shown = text(view.root.find((node) => node.type === "p" && node.props.className === "page-header__purpose"));
    act(() => view.unmount());
    return shown;
  };
  for (const item of CODING_NAV_ITEMS) {
    assert.equal(await purposeOf(item, "en"), item.purpose);
    const german = await purposeOf(item, "de");
    assert.ok(german.length > 10, item.key);
    assert.notEqual(german, item.purpose, item.key);
  }
});
