// Run: node --import ./tests/unit/register-ts.mjs --test tests/unit/phase20connect.test.mjs
//
// Phase 20.06, Administration › problems, connections and integrations: a problem leads to its fix and back, totals
// follow the filters, platform-wide changes say so, and a failed load never reads as "nothing there".
import assert from "node:assert/strict";
import { test } from "node:test";
import { createElement as h } from "react";
import { act, byId, loadModule, mount, noop, server, text, tick } from "./adminDigestRenderHarness.mjs";

const HEADER = { "/AdminHeaderSlot": { AdminHeaderActions: ({ children }) => children } };
const rowKeys = (view) => view.root.findAll((node) => node.type === "tr" && node.props["data-row-key"]).map((node) => node.props["data-row-key"]);
const row = (view, key) => view.root.find((node) => node.type === "tr" && node.props["data-row-key"] === key);
const tabs = (view, id) => Object.fromEntries(byId(view.root, id)[0].findAll((node) => node.props.role === "tab" && typeof node.type === "string")
  .map((node) => [text(node), node]));
const button = (root, label) => root.find((node) => node.type === "button" && text(node) === label);
const click = (node, event = {}) => act(async () => { node.props.onClick({ stopPropagation: noop, preventDefault: noop, ...event }); });

/** A window whose address and session storage survive a remount, like the browser's. */
function browser(search = "") {
  const kept = new Map();
  const location = { search, pathname: "/chat", hash: "" };
  return {
    innerWidth: 1400, location, addEventListener: noop, removeEventListener: noop,
    sessionStorage: { getItem: (key) => kept.get(key) ?? null, setItem: (key, value) => kept.set(key, value), removeItem: (key) => kept.delete(key) },
    history: { state: null, replaceState: (_state, _title, url) => { location.search = url.includes("?") ? url.slice(url.indexOf("?")) : ""; } },
  };
}

// --- Problems -------------------------------------------------------------------------------------------------------

const problem = (key, kind, severity, since, fix = { label: "Open", href: `/chat?fix=${key}` }) =>
  ({ key, kind, severity, title: `Title ${key}`, since, count: 1, workspace: { id: "ws_1", name: "Orders" }, fix });
const PROBLEMS = [
  problem("a", "run", "attention", "2026-11-01T00:00:00Z", null),
  problem("b", "connection", "problem", "2026-11-05T00:00:00Z"),
  problem("c", "run", "problem", "2026-11-03T00:00:00Z"),
];

// The server's contract: rows follow both filters, counts ignore them.
function problemsServer(state = { problems: PROBLEMS }) {
  return server((call) => {
    const query = new URL(call.url, "http://localhost").searchParams;
    const all = state.problems, count = (test) => all.filter(test).length;
    const kinds = [...new Set(all.map((item) => item.kind))];
    return { status: 200, body: {
      problems: all.filter((item) => (!query.get("kind") || item.kind === query.get("kind")) && (!query.get("severity") || item.severity === query.get("severity"))),
      counts: { problem: count((item) => item.severity === "problem"), attention: count((item) => item.severity === "attention"),
        by_kind: Object.fromEntries(kinds.map((kind) => [kind, count((item) => item.kind === kind)])) },
    } };
  });
}
const mountProblems = (srv, window) => mount("admin/components/problems/AdminProblemsPage.tsx", "AdminProblemsPage",
  { projects: [{ id: "ws_1", name: "Orders" }], isAdmin: true }, {
    globals: { fetch: srv.fetch, window },
    stubs: { "/useActiveWorkspace": { useActiveWorkspace: () => ["ws_1", noop] }, "/ActionMenu": { ActionMenu: () => null } },
  });

test("problems: the worst and oldest come first; a problem without a fix link says where to look", async () => {
  const view = await mountProblems(problemsServer(), browser());
  assert.deepEqual(rowKeys(view), ["c", "b", "a"]);
  assert.match(text(row(view, "a")), /No direct link\. Look under Runs/);
});

test("problems: each filter's counts follow the other filter, and the shown total is named", async () => {
  const view = await mountProblems(problemsServer(), browser());
  await click(tabs(view, "problems-severity").Problems2);
  await tick();
  assert.deepEqual(Object.keys(tabs(view, "problems-kind")), ["All2", "Connections1", "Runs1"]);
  assert.equal(text(byId(view.root, "problems-shown")[0]), "Showing 2 of 3 problems.");
  await click(tabs(view, "problems-kind").Runs1);
  await tick();
  assert.deepEqual(rowKeys(view), ["c"]);
  assert.deepEqual(Object.keys(tabs(view, "problems-severity")), ["Any severity2", "Problems1", "Attention1"]);
  assert.deepEqual(Object.keys(tabs(view, "problems-kind")), ["All2", "Connections1", "Runs1"]);
});

test("problems: a slow answer to an old filter never replaces the current one", async () => {
  const srv = problemsServer(), held = [];
  const fetch = (url, init) => (String(url).includes("severity=problem") ? new Promise((resolve) => { held.push(() => resolve(srv.fetch(url, init))); }) : srv.fetch(url, init));
  const view = await mountProblems({ fetch }, browser());
  await click(tabs(view, "problems-severity").Problems2);
  await click(tabs(view, "problems-severity").Attention1);
  await tick();
  await act(async () => { held.forEach((release) => release()); });
  await tick();
  assert.deepEqual(rowKeys(view), ["a"]);
});

test("problems: after the fix and the way back the row is gone and scope and filter are kept", async () => {
  const state = { problems: PROBLEMS }, srv = problemsServer(state), window = browser();
  const first = await mountProblems(srv, window);
  await click(tabs(first, "problems-scope")["All workspaces"]);
  await tick();
  await click(tabs(first, "problems-severity").Problems2);
  await tick();
  await click(row(first, "c").find((node) => node.props["data-testid"] === "problems-fix"));
  act(() => first.unmount());
  state.problems = PROBLEMS.filter((item) => item.key !== "c");
  const back = await mountProblems(srv, window);
  assert.deepEqual(rowKeys(back), ["b"]);
  assert.equal(tabs(back, "problems-scope")["All workspaces"].props["aria-selected"], true);
  assert.equal(text(byId(back.root, "problems-notice")[0]), "No longer listed: Title c");
  act(() => back.unmount());
  const later = await mountProblems(srv, window);
  assert.equal(byId(later.root, "problems-notice").length, 0, "the way back is used once");
});

// --- Workspaces -----------------------------------------------------------------------------------------------------

test("workspaces: open problems come first after the system Workspace; archived ones only under their status, counted by the search", async () => {
  const project = (id, name, extra = {}) => ({ id, name, description: "", is_active: true, ...extra });
  const restored = [];
  const view = await mount("admin/components/AdminProjectsSummarySection.tsx", "AdminProjectsSummarySection", {
    adminProjects: [project("a", "Alpha"), project("z", "Zulu"), project("s", "System", { is_system: true }), project("o", "Old alpha", { is_active: false })],
    problemCounts: { z: { total: 2, problem: 1 } }, handleOpenProjectQualityForm: noop, onRestoreProject: (item) => restored.push(item.id),
  }, { stubs: { "/ActionMenu": { ActionMenu: ({ items }) => items.map((item) => h("button", { key: item.label, type: "button", onClick: item.onSelect }, item.label)) } } });
  assert.deepEqual(rowKeys(view), ["s", "z", "a"]);
  await act(async () => view.root.findByProps({ type: "search" }).props.onChange({ target: { value: "alpha" } }));
  assert.deepEqual(view.root.findAllByType("option").map(text), ["Active workspaces (1)", "Inactive workspaces (1)", "All workspaces (2)"]);
  await act(async () => view.root.findByType("select").props.onChange({ target: { value: "inactive" } }));
  assert.deepEqual(rowKeys(view), ["o"]);
  await click(button(view.root, "Restore"));
  assert.deepEqual(restored, ["o"]);
});

// --- Connections ----------------------------------------------------------------------------------------------------

test("connections: the state counts follow the chosen type", async () => {
  const connection = (id, type, state) => ({ id, type, name: id, state, stateReason: "", lastTestedAt: null, availableIn: "all", workspaces: [],
    uses: { knowledge: false, tickets: false, agentTools: "off" }, owner: { kind: "platform", workspace: null }, canEdit: true, deviationCount: 0, problemsCount: 0 });
  const view = await mount("admin/components/connections/ConnectionsPage.tsx", "ConnectionsPage", { projects: [] }, { stubs: {
    ...HEADER, "/adminNavigation": { useAdminNavigation: () => ({ openAdminTab: noop }) },
    "/connectionsApi": { loadConnectionTypes: async () => [],
      listConnections: async () => ({ kind: "ok", connections: [connection("j", "jira", "failing"), connection("g", "github", "ok")] }) },
    "/ConnectionDetailPanel": { ConnectionDetailPanel: () => null }, "/AddConnectionPanel": { AddConnectionPanel: () => null },
  } });
  await act(async () => byId(view.root, "connections-type-filter")[0].props.onChange({ target: { value: "github" } }));
  const labels = Object.keys(tabs(view, "connections-state-filter"));
  assert.equal(labels[0], "All1");
  assert.ok(labels.some((label) => /^Failing0?$/.test(label)) && labels.includes("Working1"), labels.join());
});

test("connections: a failing one shows cause, affected workspaces and last test; platform-wide changes say so", async () => {
  const path = "admin/components/connections/ConnectionNotes.tsx";
  const failing = { state: "failing", stateReason: "401 Unauthorized", lastTestedAt: null, availableIn: "selected",
    workspaces: [{ id: "1", name: "Orders" }, { id: "2", name: "Ops" }, { id: "3", name: "Dev" }] };
  const view = await mount(path, "ConnectionFailure", { detail: failing, testResult: null });
  assert.match(text(view.root), /401 Unauthorized/);
  assert.match(text(view.root), /Orders, Ops, Dev/);
  assert.match(text(view.root), /Never/);
  assert.equal((await mount(path, "ConnectionFailure", { detail: { ...failing, state: "ok" }, testResult: null })).toJSON(), null);
  const tested = { state: "ok", stateReason: "", testedAt: null, checks: [] };
  assert.equal((await mount(path, "ConnectionFailure", { detail: failing, testResult: tested })).toJSON(), null, "a passed test ends the failure");
  assert.match(text((await mount(path, "PlatformScopeNote", { availableIn: "all" })).root), /every Workspace/);
  assert.equal((await mount(path, "PlatformScopeNote", { availableIn: "selected" })).toJSON(), null);
});

// --- MCP servers ----------------------------------------------------------------------------------------------------

test("MCP: on a Workspace switch the previous rows and create actions are gone in the same render", async () => {
  const base = new Proxy({
    adminProjects: [{ id: "ws_1", name: "Orders" }, { id: "ws_2", name: "Ops" }], mcpWorkspaceId: "ws_1",
    mcpServers: [{ id: "s-1", name: "context7", connected: true, transport: "http" }],
  }, { get: (target, key) => (key in target ? target[key] : noop) });
  const seen = [];
  await mount("admin/components/AdminMcpTab.tsx", "AdminMcpTab", { ctx: base }, { stubs: {
    ...HEADER, "/useActiveWorkspace": { useActiveWorkspace: () => ["ws_2", noop] },
    "/useMcpAllowStatus": { useMcpAllowStatus: () => ({ status: null, reload: noop }) },
    "/AdminMcpTabModals": { AdminMcpTabModals: () => null },
    "/AdminMcpServerList": { AdminMcpServerList: ({ servers, empty }) => { seen.push([servers.length, empty.text, Boolean(empty.action)]); return null; } },
  } });
  assert.deepEqual(seen[0], [0, "Loading the MCP servers of this Workspace…", false]);
});

// --- REST APIs and calls --------------------------------------------------------------------------------------------

const definition = (id, connections, warnings = 0) => ({ id, key: id, name: id, source_kind: "openapi", operations: 1, enabled_operations: 1, connections, warnings });

test("REST APIs: one without a connection reads as not callable and leads straight to its connections", async () => {
  const opened = [];
  const view = await mount("admin/components/restApis/RestApisPage.tsx", "RestApisPage", { projects: [] }, { stubs: {
    ...HEADER, "/restApisApi": { listDefinitions: async () => [definition("fine", 1), definition("bare", 0), definition("warned", 1, 2)] },
    "/RestApiAddPanel": { RestApiAddPanel: () => null },
    "/RestApiDetailPanel": { RestApiDetailPanel: (props) => { opened.push([props.definitionId, props.initialTab]); return null; } },
  } });
  assert.match(text(row(view, "bare")), /Not callable/);
  assert.doesNotMatch(text(row(view, "fine")), /Not callable/);
  assert.deepEqual(Object.keys(tabs(view, "rest-api-filter")), ["All3", "Needs attention2"]);
  await click(tabs(view, "rest-api-filter")["Needs attention2"]);
  assert.deepEqual(rowKeys(view), ["bare", "warned"]);
  await click(button(row(view, "bare"), "Add connection"));
  assert.deepEqual(opened.at(-1), ["bare", "connections"]);
});

test("REST calls: the link's API and operation are preselected; a row explains its scope, and a missing one is not \"none\"", async () => {
  const queries = [];
  const call = { id: "c1", tool_name: "rest__demo__list", status: "failed", failure_category: "", http_status: 500, scope: {}, records: 0,
    dropped_out_of_scope: 0, duration_ms: 12, user_id: null, workspace_id: null, started_at: null, error: "boom", user_name: "Ann", workspace_name: "Orders" };
  const view = await mount("admin/components/restApis/RestApiCallsPage.tsx", "RestApiCallsPage", {}, {
    globals: { window: browser("?rest_api=d1&rest_op=op1") },
    stubs: { ...HEADER, "/restApisApi": { listDefinitions: async () => [definition("d1", 1)], loadDefinition: async () => ({ operations: [{ id: "op1", op_key: "list" }] }),
      listCalls: async (query) => { queries.push(query); return [call]; } } },
  });
  assert.equal(queries[0], "limit=200&definition_id=d1&op_id=op1");
  assert.equal(byId(view.root, "rest-calls-operation")[0].props.value, "op1");
  assert.match(text(row(view, "c1")), /Not recorded/);
  await click(row(view, "c1"));
  const panel = text(byId(view.root, "rest-call-panel")[0]);
  for (const part of ["demo › list", "boom", "500", "Not recorded", "Ann", "Orders"]) assert.ok(panel.includes(part), part);
});

// --- Databases ------------------------------------------------------------------------------------------------------

test("databases: a failed load of the queries says so and can be repeated; it never claims there are none", async () => {
  let broken = true;
  const Null = () => null;
  const readJson = async () => { if (broken) throw new Error("down"); return []; };
  const view = await mount("admin/components/databases/AdminDatabasesTab.tsx", "AdminDatabasesTab", { ctx: { readJson } }, { stubs: {
    ...HEADER, "/AddDatabaseConnectorModal": { AddDatabaseConnectorModal: Null }, "/AddDatabaseToolModal": { AddDatabaseToolModal: Null },
    "/ManagedDatabaseConnectorCard": { ManagedDatabaseConnectorCard: Null }, "/AutomationIcon": { AutomationIcon: Null },
  } });
  assert.doesNotMatch(text(view.root), /No queries/);
  assert.match(text(byId(view.root, "database-queries-error")[0]), /could not be loaded/);
  broken = false;
  await click(button(view.root, "Reload"));
  await tick();
  assert.match(text(view.root), /No queries by agents yet\./);
});

// --- Channels -------------------------------------------------------------------------------------------------------

test("channels: a failed delivery is found from the channel's panel with target and reason", async () => {
  const channel = (id, name, project_name) => ({ id, plugin_id: "slack", name, description: "", project_id: null, project_name, enabled: true, config: {},
    status: "running", updated_at: null, config_fields: [] });
  const log = (id, channel_config_id, status) => ({ id, channel_config_id, status, target: "#alerts", last_error: "403 not in channel",
    event_type: "approval.requested", created_at: null });
  const ctx = new Proxy({
    channels: [channel(1, "Fine", "Ops"), channel(2, "Broken", null)], channelSessions: [], channelDeliveryTargets: [], projects: [], availableChannels: [],
    filteredAvailableChannels: [], channelDeliveryLogs: [log("l1", 2, "dead_letter"), log("l2", 1, "sent"), log("l3", null, "failed")],
    configuringChannel: null, showAddChannel: false, channelFormValues: {}, channelConfigJson: "{}", channelFormName: "", channelFormProjectId: "",
    channelDeliveryProjectId: "", channelDeliveryEventType: "", channelDeliveryChannelId: "", channelDeliveryTarget: "", channelCatalogSearch: "",
    getChannelIconColor: () => "inherit", renderChannelIcon: () => null, formatRelativeTime: () => "just now",
  }, { get: (target, key) => (key in target ? target[key] : noop) });
  const view = await mount("admin/components/AdminChannelsTab.tsx", "AdminChannelsTab", { ctx }, { stubs: HEADER });
  await click(button(byId(view.root, "channel-failures")[0], "Broken (1)"));
  const failed = text(byId(view.root, "channel-failed-deliveries")[0]);
  assert.match(failed, /#alerts/);
  assert.match(failed, /403 not in channel/);
  assert.equal(byId(view.root, "channel-no-workspace").length, 1);
  await click(row(view, "1"));
  assert.equal(byId(view.root, "channel-failed-deliveries").length, 0);
});

// --- Webhooks, schedulers, actions ----------------------------------------------------------------------------------

test("webhooks: Outbound stays active when the reload remounts the page", async () => {
  const window = browser("?area=admin&tab=webhooks");
  const stubs = { "/InboundWebhooksPage": { InboundWebhooksPage: () => "inbound" }, "/AdminOutboundDeliverySection": { AdminOutboundDeliverySection: () => null },
    "/AdminOutboundWebhooksSection": { AdminOutboundWebhooksSection: ({ outboundWebhooks }) => outboundWebhooks.map((hook) => hook.name).join() } };
  const open = (names) => mount("admin/components/AdminWebhooksTab.tsx", "AdminWebhooksTab",
    { ctx: { outboundWebhookDeliveries: [], outboundWebhooks: names.map((name) => ({ name })) } }, { stubs, globals: { window } });
  const first = await open([]);
  assert.match(text(first.root), /inbound/);
  await click(tabs(first, "webhooks-direction").Outbound);
  act(() => first.unmount());
  const again = await open(["New sink"]);
  assert.match(text(again.root), /New sink/);
  assert.match(window.location.search, /^\?area=admin&tab=webhooks&/, "the rest of the address is kept");
});

test("webhooks: failed deliveries come first and the panel shows the last error", async () => {
  const hook = (id, last_delivery_status, last_error = null) => ({ id, name: id, project_id: null, url_masked: "https://x", event_types: [], is_active: true,
    last_delivery_status, last_error });
  const table = await mount("admin/components/AdminOutboundWebhookTable.tsx", "AdminOutboundWebhookTable",
    { outboundWebhooks: [hook("fine", "delivered"), hook("bad", "failed", "410 Gone")], projects: [], onEdit: noop, onToggleActive: noop, onDelete: noop });
  assert.deepEqual(rowKeys(table), ["bad", "fine"]);
  const drawer = await mount("admin/components/AdminOutboundWebhookDrawer.tsx", "AdminOutboundWebhookDrawer", {
    show: true, isEditing: true, entry: hook("bad", "failed", "410 Gone"), projects: [], name: "bad", setName: noop, url: "", setUrl: noop, projectId: "",
    setProjectId: noop, eventOptions: [], selectedEvents: [], setSelectedEvents: noop, error: null, loading: false, signingSecret: null, onSave: noop, onClose: noop });
  assert.match(text(byId(drawer.root, "outbound-webhook-last-error")[0]), /410 Gone.*target URL/);
});

test("schedulers sort by next run with paused ones last; actions whose last run failed come first", () => {
  const { sortSchedulers } = loadModule("admin/components/scheduler/schedulerRowWords.tsx");
  const plan = (id, next_run, is_active = true) => ({ id, next_run, is_active });
  const sorted = sortSchedulers([plan("paused", "2026-01-01T00:00:00Z", false), plan("none", null), plan("late", "2027-02-01T00:00:00Z"), plan("soon", "2027-01-01T00:00:00Z")]);
  assert.equal(sorted.map((item) => item.id).join(), "soon,late,none,paused");
  const { failedFirst } = loadModule("admin/components/failedFirst.ts");
  assert.equal(failedFirst([{ id: "ok", last_run_status: "success" }, { id: "bad", last_run_status: "failed" }]).map((item) => item.id).join(), "bad,ok");
});

test("actions: opening a failed run names the step that failed above the full pipeline", async () => {
  const step = (step_id, position, status, error = null) => ({ step_id, position, name: `Step ${step_id}`, step_type: "analysis", status, error, fix_attempts: 0, session_ids: [], output_keys: [] });
  const open = (status, steps_log) => mount("admin/components/AdminTaskRunDetail.tsx", "AdminTaskRunDetail", { run: { status, error: null, steps_log } });
  const failed = await open("failed", [step("a", 1, "success"), step("b", 2, "error", "Bad key")]);
  assert.equal(text(byId(failed.root, "action-failed-step")[0]), "Failed at step 2: Step b");
  const fine = await open("success", [step("a", 1, "success")]);
  assert.equal(byId(fine.root, "action-failed-step").length, 0);
});
