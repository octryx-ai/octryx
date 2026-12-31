// Run: node --import ./tests/unit/register-ts.mjs --test tests/unit/workAllItemsList.test.mjs
//
// All items in the real Work area with more than 1000 items: board, table count and pages, source filter, and a
// Workspace switch in the middle of the load. The real list loader runs against a fake server.
import assert from "node:assert/strict";
import { test } from "node:test";
import { createElement } from "react";

import { loadWorkItems } from "../../src/chat/work/workApi.ts";
import { settle } from "./mobileRoleHarness.mjs";
import { act, box, load, noop, render, text } from "./renderGuardHarness.mjs";

const Null = () => null;
const PROJECTS = [{ id: "p1", name: "Alpha" }, { id: "p2", name: "Beta" }];
const MY_WORK = { state: { kind: "unavailable" }, scope: "all", scopeChosen: true, changing: false, setScope: noop };
const PLUGIN_SLOTS = { entries: [] };

const item = (id, source, state) => ({
  id, title: `Title ${id}`, source_key: id, source_type: source, source_status: "Open", work_state: state,
  sync_state: "imported", labels: [], fix_versions: [],
});
// 191 open items among the first 1000; 60 more, and the only "platform" ones, come after them.
const LARGE = Array.from({ length: 1060 }, (_, index) => (index < 1000
  ? item(`a${index}`, "jira", index < 191 ? "planning" : "done") : item(`a${index}`, "platform", "planning")));
const SMALL = [item("b0", "jira", "planning")];

function serve(lists, hold = () => null) {
  const asked = [];
  globalThis.fetch = async (url) => {
    const params = new URL(String(url), "http://x").searchParams;
    const workspace = params.get("project_id");
    const offset = Number(params.get("offset"));
    asked.push(workspace);
    await hold(workspace, offset);
    const list = lists[workspace];
    const items = list.slice(offset, offset + Number(params.get("limit")));
    const next = offset + items.length < list.length ? offset + items.length : null;
    return { ok: true, status: 200, statusText: "", json: async () => ({ items, total: list.length, next_offset: next }) };
  };
  return asked;
}

function fakeWindow(search) {
  const listeners = [];
  const location = {};
  const go = (href) => {
    const url = new URL(href, "https://octryx.example");
    Object.assign(location, { href: url.href, search: url.search, pathname: url.pathname, origin: url.origin });
  };
  go(`/chat${search}`);
  return {
    location, history: { state: null, replaceState: (_state, _title, url) => go(url) },
    localStorage: { getItem: () => null, setItem: noop, removeItem: noop },
    addEventListener: (name, fn) => listeners.push([name, fn]), removeEventListener: noop,
    dispatchEvent: (event) => { listeners.filter(([name]) => name === event.type).forEach(([, fn]) => fn(event)); return true; },
  };
}

class FakeCustomEvent {
  constructor(type, init) { this.type = type; this.detail = init?.detail; }
}

function areaStubs(seen) {
  return {
    workApi: { loadWorkItems, loadWorkflows: async () => [] },
    workIntakeApi: { loadIntakeOverview: async () => ({ intakes: [] }) },
    useMyWork: { useMyWork: () => MY_WORK }, usePluginSlots: { usePluginSlots: () => PLUGIN_SLOTS },
    pluginUiApi: { desktopFetch: noop }, PageHeader: { PageHeader: box("header") }, AreaTitle: { AreaTitle: Null },
    WorkAreaNav: { WorkAreaNav: Null }, WorkFilters: { WorkFiltersBar: (props) => { seen.filters = props; return null; } },
    DataTable: { DataTable: (props) => { seen.rows = props.rows; return null; } },
    WorkMyWork: { WorkMyWorkPanel: Null, WorkScopeSwitch: Null }, WorkProblemsLine: { WorkProblemsLine: Null },
    WorkItemDetailPanel: { WorkItemDetailPanel: Null }, WorkJiraWriteback: { WorkJiraWriteback: Null },
    WorkPlansPage: { WorkPlansPage: Null }, WorkRunsPage: { WorkRunsPage: Null }, WorkEpicsPage: { WorkEpicsPage: Null },
    WorkFlowsPage: { WorkFlowsPage: Null }, WorkIntakePage: { WorkIntakePage: Null }, WorkPluginPage: { WorkPluginPage: Null },
    WorkOutcome: { WorkspaceOutcomeSection: Null }, WorkTrends: { WorkspaceTrendsSection: Null },
  };
}

// The list loads over several round trips; wait until the page is no longer moving.
const settled = async () => { for (let i = 0; i < 6; i += 1) await settle(); };

async function openWork(page) {
  const window = fakeWindow(`?area=work&work_view=${page}&workspace_id=p1`);
  const globals = { window, Event, CustomEvent: FakeCustomEvent };
  const seen = {};
  const { WorkAreaWorkspace } = load("chat/work/WorkAreaWorkspace.tsx", areaStubs(seen), globals);
  const { storeWorkspacePreference } = load("features/workspace/activeWorkspace.ts", {}, globals);
  const view = await render(WorkAreaWorkspace, { projects: PROJECTS });
  await settled();
  const find = (testid) => view.root.find((node) => typeof node.type === "string" && node.props["data-testid"] === testid);
  return {
    view, seen, find,
    filterSource: (sourceType) => act(async () => { seen.filters.setFilters({ ...seen.filters.filters, sourceType }); }),
    next: () => act(async () => { find("work-table-pager").findAll((node) => node.type === "button")[1].props.onClick(); }),
    switchTo: async (id) => { await act(async () => { storeWorkspacePreference(id); }); await settled(); },
    close: () => act(() => view.unmount()),
  };
}

test("the table counts and pages the open items past the first 1000", async () => {
  serve({ p1: LARGE });
  const work = await openWork("table");
  assert.match(text(work.find("work-table-pager")), /1–50 of 251/, "191 open items in the first 1000, 60 after them");
  assert.match(text(work.find("work-table-done")), /809 done items hidden/);
  for (let page = 0; page < 5; page += 1) await work.next();
  assert.match(text(work.find("work-table-pager")), /251–251 of 251/);
  assert.equal(work.seen.rows.length, 1);
  work.close();
});

test("the source filter offers and finds a source that only appears after 1000 items", async () => {
  serve({ p1: LARGE });
  const work = await openWork("table");
  assert.deepEqual([...work.seen.filters.options.sourceTypes], ["jira", "platform"]);
  await work.filterSource("platform");
  assert.match(text(work.find("work-table-pager")), /1–50 of 60/);
  assert.ok(work.seen.rows.every((row) => row.source_type === "platform"));
  work.close();
});

test("the board shows the items past the first 1000 and counts them", async () => {
  serve({ p1: LARGE });
  const work = await openWork("board");
  const column = work.view.root.find((node) => node.type === "section" && node.props["data-state"] === "planning");
  assert.equal(text(column.find((node) => node.type === "strong")), "251");
  assert.match(text(column), /Title a1059/);
  work.close();
});

test("switching the Workspace during the load stops the old pages and shows only the chosen Workspace", async () => {
  let release;
  const held = new Promise((resolve) => { release = resolve; });
  const huge = Array.from({ length: 4000 }, (_, index) => item(`a${index}`, "jira", "planning"));
  const asked = serve({ p1: huge, p2: SMALL }, (workspace, offset) => (workspace === "p1" && offset ? held : null));
  const work = await openWork("board");
  await work.switchTo("p2");
  assert.match(text(work.view.root), /Title b0/);
  await act(async () => { release(); });
  await settled();
  assert.equal(asked.filter((workspace) => workspace === "p1").length, 5, "the first page and the four in flight");
  assert.match(text(work.view.root), /Title b0/);
  assert.doesNotMatch(text(work.view.root), /Title a\d/);
  work.close();
});

test("a list that stays short is shown with a notice", async () => {
  serve({ p1: [...SMALL, ...SMALL] });
  const work = await openWork("board");
  assert.match(text(work.view.root), /Title b0/);
  assert.match(text(work.view.root), /Showing 1 of 2 items/);
  work.close();
});
