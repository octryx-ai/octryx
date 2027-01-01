// Run: node --import ./tests/unit/register-ts.mjs --test tests/unit/phase20agents.test.mjs
//
// Agents, workflow definitions, checks, effective setup, tools, flows and the phone's run start: a failed load never
// reads as an empty list, filters survive opening an item, and definition, run and session have their own links.
import assert from "node:assert/strict";

import { test } from "node:test";

import { createElement as h } from "react";

import TestRenderer from "react-test-renderer";

import { byId, loadModule, noop, server, tick } from "./adminDigestRenderHarness.mjs";

import { act, box, flush, icon, load, render, text } from "./renderGuardHarness.mjs";

import { workspaceFirst } from "../../src/admin/components/agentsTab/agentsOverviewModel.ts";

import {
  filterCheckResults, linkedWorkflowId, orderCheckResults, orderedOutcomes, workflowIdsByKey,
} from "../../src/admin/components/agentsWorkflows/workflows/checkResultsModel.ts";

import { activeFilterLabels, activeFirst } from "../../src/admin/components/agentsWorkflows/workflows/workflowListModel.ts";

import { readCheckResults, readWorkflowsOverview } from "../../src/admin/components/agentsWorkflows/workflows/workflowsModel.ts";

import { coreFirst } from "../../src/admin/components/toolCatalog/toolCatalogModel.ts";

import { filterFlows, orderFlows } from "../../src/chat/work/flows/flowListModel.ts";

const ADMIN = "admin/components/";

const button = (root, label) => root.findAll((node) => node.type === "button" && text(node) === label)[0];

const labelled = (root, label) => root.findAll((node) => typeof node.type === "string" && node.props["aria-label"] === label)[0];

const click = async (node, event = {}) => { await act(async () => { node.props.onClick(event); }); await tick(); };

const pick = async (node, value) => { await act(async () => { node.props.onChange({ target: { value } }); }); await tick(); };

async function show(Component, props = {}) {
  let view;
  await act(async () => { view = TestRenderer.create(h(Component, props)); });
  await tick();
  return view;
}

function browser(search = "", elements = () => null) {
  const location = { search, pathname: "/chat", origin: "http://localhost", href: `http://localhost/chat${search}`, hash: "" };
  const history = { state: null, replaceState: (_state, _title, next) => {
    const url = new URL(next, "http://localhost");
    Object.assign(location, { search: url.search, href: url.toString() });
  } };
  return {
    location,
    globals: {
      window: { location, history, addEventListener() {}, removeEventListener() {}, setTimeout, clearTimeout },
      document: { activeElement: null, addEventListener() {}, removeEventListener() {}, querySelector: elements },
    },
  };
}

// --- Agents ---------------------------------------------------------------------------------------------------------

const AGENTS = [
  { id: "a-1", name: "Writer", projectId: "p-1", capabilityCeiling: "change", isActive: true },
  { id: "a-2", name: "Reader", projectId: "p-1", capabilityCeiling: "read_only", isActive: true },
];

const agentsCtx = (overrides = {}) => ({
  projects: [{ id: "p-1", name: "Alpha" }], panelAgents: AGENTS, handleOpenAgentForm: noop, setSelectedAgentPanelId: noop,
  readJson: async () => ({ usage: { "a-1": 5 }, builtins: [
    { key: "worker", name: "Worker", description: "", capability_ceiling: "change", default_workflow_key: "", row: false }] }),
  ...overrides,
});

// --- Workflow definitions -------------------------------------------------------------------------------------------

const FLOWS = { flows: [
  { flow_id: "f0", key: "old-one", title: "Old one", capability_class: "change", status: "published", is_active: false },
  { flow_id: "f1", key: "bug-fix", title: "Bug fix", capability_class: "read_only", status: "published", is_active: true },
] };

const workflowsPage = (page) => loadModule(`${ADMIN}agentsWorkflows/workflows/WorkflowsPage.tsx`, { globals: page.globals,
  stubs: { "/PhasedWorkflowEditor": { PhasedWorkflowEditor: () => h("div", { "data-testid": "editor" }) } } }).WorkflowsPage;

// --- Check results --------------------------------------------------------------------------------------------------

const RESULTS = { results: [
  { id: "r1", session_id: "s-1", workflow_key: "bug-fix", runtime: "octryx_claude", state: "passed", created_at: "2026-12-03T08:00:00Z", results: [] },
  { id: "r2", session_id: "s 2", workflow_key: "bug-fix#build", runtime: "octryx_claude", state: "stop_blocked", created_at: "2026-12-01T08:00:00Z", results: [
    { type: "citations_present", outcome: "passed", blocking: true },
    { type: "judge", outcome: "failed", blocking: false, description: "Tone" },
    { type: "tool_called", outcome: "failed", blocking: true, description: "Evidence retrieved", detail: "No search was run." }] },
  { id: "r3", session_id: null, workflow_key: "gone", runtime: "replay", state: "stop_blocked", created_at: "2026-12-02T08:00:00Z", results: [] },
] };

const checksPage = () => loadModule(`${ADMIN}agentsWorkflows/workflows/CheckResultsTable.tsx`, { globals: browser().globals }).CheckResultsTable;

const checksJson = (results) => async (url) => (url.includes("/workflow-checks/") ? results : FLOWS);

// --- Effective setup ------------------------------------------------------------------------------------------------

const OPTIONS = { projects: [{ id: "p-1", name: "Alpha" }], users: [{ id: "u-1", username: "dana" }], agents: [{ id: "a-1", name: "Coder" }],
  workflows: [{ key: "bug-fix", title: "Bug fix", capability: "change" }] };

const setupFor = (url) => ({ summary: { workflow_key: /agent_id=a-1/.test(url) ? "for-coder" : "for-nobody" }, parts: [], budget: {} });

function setupPage() {
  const state = { fail: false, hold: null };
  const srv = server(({ url }) => {
    if (url.includes("/options")) return { status: 200, body: OPTIONS };
    return state.fail ? { status: 500, body: { detail: "Setup refused" } } : { status: 200, body: setupFor(url) };
  });
  const fetch = async (url, init) => {
    const hold = String(url).includes("/options") ? null : state.hold;
    if (hold) await hold;
    return srv.fetch(url, init);
  };
  const { EffectiveSetupPage } = loadModule(`${ADMIN}agentsWorkflows/effectiveSetup/EffectiveSetupPage.tsx`, { globals: { fetch } });
  return { state, EffectiveSetupPage };
}

const values = (view) => view.root.findAllByType("select").map((node) => node.props.value);

// --- Flows ----------------------------------------------------------------------------------------------------------

const flow = (id, extra = {}) => ({ id, name: id, active: true, schedule: null, month_cost_usd: 0, budget: {}, runs: [], ...extra });

const flowsPage = (readJson) => load("chat/work/flows/WorkFlowsPage.tsx", { chatApiClient: { readJson }, TimeText: { TimeText: (p) => p.value },
  GenerateFlow: { GenerateFlow: box("generate") }, WorkFlowTargets: { WorkFlowTargets: () => null, BIND_HINT: "" } }).WorkFlowsPage;

// --- Phone: start a run ---------------------------------------------------------------------------------------------

const settle = () => act(async () => { await new Promise((resolve) => setTimeout(resolve, 10)); });

const SHEET = { icons: { Icon: icon }, BottomSheet: { BottomSheet: box("sheet") }, RunStart: { RunStart: box("run-start") } };

const ITEM = { id: "i1", key: "OPS-1", title: "Fix it", projectId: "w1", state: "ready", source: "jira" };

export { assert, test, h, byId, loadModule, noop, tick, act, flush, load, render, text, workspaceFirst, filterCheckResults, linkedWorkflowId, orderCheckResults, orderedOutcomes, workflowIdsByKey, activeFilterLabels, activeFirst, readCheckResults, readWorkflowsOverview, coreFirst, filterFlows, orderFlows, ADMIN, button, labelled, click, pick, show, browser, agentsCtx, FLOWS, workflowsPage, RESULTS, checksPage, checksJson, setupPage, values, flow, flowsPage, settle, SHEET, ITEM };
