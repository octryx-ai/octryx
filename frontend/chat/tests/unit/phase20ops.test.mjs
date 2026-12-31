// Run: node --import ./tests/unit/register-ts.mjs --test tests/unit/phase20ops.test.mjs
// Operations pages: totals belong to the filters shown, problems come first, and a page returns to where it was left.
import assert from "node:assert/strict";
import { test } from "node:test";
import { createElement } from "react";
import { attentionBreakdown, sortAttention } from "../../src/admin/components/observability/overviewModel.ts";
import { healthList } from "../../src/admin/components/observability/healthModel.ts";
import { runTimeline } from "../../src/admin/components/observability/runsModel.ts";
import { budgetsByUse, unpricedModels } from "../../src/admin/components/observability/usageModel.ts";
import { load } from "./adminPartsLoader.mjs";
import { act, byTestId, server, text, tick } from "./settingsRenderHarness.mjs";
import { all, createAsync } from "./adminGuardRenderers.mjs";
import { jsonRoutes, loadStubbed, stubs } from "./adminGuardStubLoader.mjs";
import { button } from "./adminGuardTreeReaders.mjs";

const OB = "admin/components/observability";

function browser(search = "", saved = new Map()) {
  const window = {
    location: { search, origin: "http://localhost", pathname: "/chat", href: `http://localhost/chat${search}`, assign() {} },
    history: { state: null, length: 1, replaceState(_state, _title, next) {
      window.location.href = next;
      window.location.search = new URL(next).search;
    } },
    sessionStorage: { getItem: (key) => saved.get(key) ?? null, setItem: (key, value) => saved.set(key, value), removeItem: (key) => saved.delete(key) },
    setTimeout, clearTimeout,
  };
  return window;
}

/** A readJson whose list answers are resolved by hand, in any order. */
function manual() {
  const pending = [];
  return { pending, readJson: (url) => new Promise((resolve, reject) => pending.push({ url, resolve, reject })) };
}

const settle = (callback) => act(async () => { callback(); await Promise.resolve(); });
const alerts = (view) => all(view, "div").filter((node) => node.props.role === "alert");
const select = (view, label) => all(view, "select").find((node) => node.props["aria-label"] === label);
const rowsOf = (view) => all(view, "tr").filter((node) => node.props["data-row-key"]);

test("the attention tile counts every item, also one of an unknown kind", () => {
  const item = (label) => ({ label });
  assert.equal(attentionBreakdown([item("✕ failing"), item("! budget"), item("! outdated")]), "1 failing · 2 other");
});

test("attention items are ordered by severity, then the oldest first; an unreadable age stays last", () => {
  const item = (title, severity, age) => ({ title, severity, age });
  const sorted = sortAttention([item("a", "attention", "9 d"), item("b", "danger", "5 min"), item("c", "danger", "–"), item("d", "danger", "2 h")]);
  assert.deepEqual(sorted.map((entry) => entry.title), ["d", "b", "c", "a"]);
});

const component = (name, status, since = null) => ({ component: name, status, since, last_check: "2026-01-02T00:00:00Z", detail: "", link: { tab: "usage", label: "Usage" } });
const GROUPS = [
  { key: "core", label: "Core", owner: "Platform", rows: [component("API", "ok"), component("Cache", "disabled")] },
  { key: "ext", label: "External", owner: "Connections", rows: [component("Mail", "unknown"), component("Queue", "failing", "2026-01-02T00:00:00Z"),
    component("Index", "failing", "2026-01-01T00:00:00Z"), component("Search", "degraded")] },
];

test("a failing component leads every healthy one whatever its group; unknown is never healthy", () => {
  assert.deepEqual(healthList(GROUPS).map((row) => row.component), ["Index", "Queue", "Search", "Mail", "API", "Cache"]);
});

test("a run's steps and tool calls read in the order they happened, with the last problem marked", () => {
  const step = (time, outcome) => ({ time, kind: "model", outcome, gate: null });
  const detail = { outcome: "failed", steps: [step("2026-01-01T10:00:00Z", "completed"), step("2026-01-01T10:00:09Z", "failed")],
    tools: [{ tool: "search", status: "error", duration_ms: 1, time: "2026-01-01T10:00:04Z" }] };
  const timeline = runTimeline(detail);
  assert.deepEqual(timeline.map((entry) => entry.kind), ["step", "tool", "step"]);
  assert.deepEqual(timeline.map((entry) => entry.lastProblem), [false, false, true]);
  assert.ok(runTimeline({ ...detail, outcome: "completed" }).every((entry) => !entry.lastProblem));
});

test("a partly priced model is a price gap; the budget closest to its cap comes first", () => {
  const model = (name, pricing, unpriced) => ({ model: name, pricing, unpriced_tokens: unpriced });
  assert.deepEqual(unpricedModels([model("a", "priced", 5), model("b", "priced", 0), model("c", "not_billed", 9)]).map((row) => row.model), ["a"]);
  assert.deepEqual(budgetsByUse([{ percent: null }, { percent: 10 }, { percent: 92 }]).map((row) => row.percent), [92, 10, null]);
});

const OVERVIEW = {
  checked_at: "2026-03-04T05:06:07Z",
  attention: [{ severity: "danger", label: "✕ failing", title: "Index", cause: "Disk full", age: "3 h", action: "Open", link: { tab: "usage", label: "" } }],
  health: { summary: { ok: 4, failing: 0, degraded: 0, unknown: 2, disabled: 0 }, strip: [{ key: "q", label: "Queue", status: "unknown", counts: { unknown: 2 }, detail: "" }] },
  spend: { month_spend: 1, priced_coverage: null, since: "2026-03-01T00:00:00Z" },
  decisions_today: { by_outcome: {}, total: 0, allowed: 0 },
};

test("the overview leads with problems, never calls unknown OK, and keeps the last state when a refresh fails", async () => {
  let fail = false;
  const readJson = async () => { if (fail) throw new Error("down"); return OVERVIEW; };
  const { ObservabilityOverviewPage } = loadStubbed(`${OB}/ObservabilityOverviewPage.tsx`, [], { window: browser() });
  const view = await createAsync(createElement(ObservabilityOverviewPage, { projects: [], readJson }));
  const page = text(view.root);
  assert.ok(page.indexOf("Disk full") < page.indexOf("Spend · March"));
  assert.ok(!page.includes("✓ OK") && page.includes("2 unknown"));
  assert.ok(!page.includes("all platform-billed tokens are priced"), "an unknown coverage is not full coverage");
  fail = true;
  await act(async () => button(view, "Refresh").props.onClick());
  assert.equal(alerts(view).length, 1);
  assert.ok(text(view.root).includes("Disk full") && text(view.root).includes("Checked"));
  fail = false;
  await act(async () => button(view, "Try again").props.onClick());
  assert.equal(alerts(view).length, 0);
});

test("a health tile opens Health already filtered", async () => {
  const saved = new Map();
  const window = browser("", saved);
  const { ObservabilityOverviewPage } = loadStubbed(`${OB}/ObservabilityOverviewPage.tsx`, [], { window });
  const view = await createAsync(createElement(ObservabilityOverviewPage, { projects: [], readJson: async () => OVERVIEW }));
  act(() => all(view, "button").find((node) => text(node).startsWith("Queue")).props.onClick());
  const { ObservabilityHealthPage } = loadStubbed(`${OB}/ObservabilityHealthPage.tsx`, [], { window });
  const health = await createAsync(createElement(ObservabilityHealthPage, { projects: [], readJson: async () => ({ checked_at: null, summary: {}, groups: GROUPS }) }));
  assert.deepEqual(rowsOf(health).map((row) => text(row.children[0])), ["MailExternal"]);
  act(() => all(health, "button").find((node) => text(node).startsWith("All")).props.onClick());
  assert.equal(rowsOf(health).length, 6);
  assert.ok(button(health, "Open Usage"), "the fix is a real button, reachable by keyboard");
});

const run = (key, name) => ({ run_key: key, session_id: "s", time: null, duration_ms: null, workspace_name: name, user_name: null, agent_label: null,
  source: "chat", outcome: "failed", tool_count: 0, tool_failed: 0, cost: 0, cost_state: "priced" });
const runPage = (total, items) => ({ window_hours: 24, page: 1, page_size: 50, total, total_in_window: 90, items });
const loadRuns = (window) => loadStubbed(`${OB}/ObservabilityRunsPage.tsx`, ["./WorkflowRunsSection", "./RunDrawer"], { window }).ObservabilityRunsPage;

test("the runs total always belongs to the filters shown, also when an older answer arrives last", async () => {
  const { pending, readJson } = manual();
  const view = await createAsync(createElement(loadRuns(browser()), { projects: [], readJson }));
  await settle(() => pending[0].resolve(runPage(90, [run("a", "Alpha")])));
  assert.ok(text(view.root).includes("90 of 90 runs"));
  await act(async () => select(view, "Outcome").props.onChange({ target: { value: "failed" } }));
  assert.ok(!text(view.root).includes("90 of 90 runs"), "the old total is not shown under the new filter");
  await act(async () => select(view, "Source").props.onChange({ target: { value: "chat" } }));
  await settle(() => pending[2].resolve(runPage(3, [run("b", "Beta")])));
  await settle(() => pending[1].resolve(runPage(40, [run("c", "Gamma")])));
  assert.ok(text(view.root).includes("3 of 90 runs"));
  assert.deepEqual(rowsOf(view).map((row) => row.props["data-row-key"]), ["b"]);
});

test("a failed filter shows the problem without the rows of the previous one, and can be retried", async () => {
  const { pending, readJson } = manual();
  const view = await createAsync(createElement(loadRuns(browser()), { projects: [], readJson }));
  await settle(() => pending[0].resolve(runPage(1, [run("a", "Alpha")])));
  await act(async () => select(view, "Outcome").props.onChange({ target: { value: "failed" } }));
  await settle(() => pending[1].reject(new Error("down")));
  assert.equal(rowsOf(view).length, 0);
  assert.ok(!text(view.root).includes("No runs match"), "a failure is not an empty result");
  await act(async () => button(view, "Try again").props.onClick());
  await settle(() => pending[2].resolve(runPage(1, [run("b", "Beta")])));
  assert.deepEqual([rowsOf(view).length, alerts(view).length], [1, 0]);
});

test("runs come back with their filters and page; no hit names the window and offers a reset", async () => {
  const saved = new Map();
  const { readJson, calls } = jsonRoutes({ "/api/v1/observability/runs?": runPage(0, []) });
  const first = await createAsync(createElement(loadRuns(browser("?outcome=failed", saved)), { projects: [], readJson }));
  assert.ok(calls[0].url.includes("outcome=failed"));
  await act(async () => select(first, "Source").props.onChange({ target: { value: "gateway" } }));
  act(() => first.unmount());
  const again = await createAsync(createElement(loadRuns(browser("", saved)), { projects: [], readJson }));
  assert.ok(calls.at(-1).url.includes("outcome=failed") && calls.at(-1).url.includes("source=gateway"));
  assert.ok(text(again.root).includes("No runs match these filters in the last 24 h."));
  await act(async () => button(again, "Reset filters").props.onClick());
  assert.equal(calls.at(-1).url, "/api/v1/observability/runs?window_hours=24&page=1");
});

test("a page beyond the filtered result moves to its last page", async () => {
  const saved = new Map([["octryx:ops-view:runs", JSON.stringify({ page: 9 })]]);
  const { readJson, calls } = jsonRoutes({ "/api/v1/observability/runs?": runPage(60, []) });
  await createAsync(createElement(loadRuns(browser("", saved)), { projects: [], readJson }));
  await tick();
  assert.ok(calls[0].url.includes("page=9") && calls.at(-1).url.includes("page=2"));
});

const decision = { id: "d1", time: null, outcome: "denied", gate: "cedar", what: "Write file", who: "Ann", decided_by: null, workspace_name: null,
  rule: "no-writes", approval_id: "ap-1" };

test("decisions: a nested link keeps its own Enter, a run returns to its decision, Show all leaves the policy link", async () => {
  const window = browser("?tab=observabilityDecisions&policy=pol-1");
  const { ObservabilityDecisionsPage } = loadStubbed(`${OB}/ObservabilityDecisionsPage.tsx`, ["./DecisionDrawer", "./RunDrawer"], { window });
  const { readJson, calls } = jsonRoutes({ "/api/v1/observability/decisions/today": { by_outcome: {}, total: 0, allowed: 5 },
    "/api/v1/observability/decisions": { window_hours: 168, page: 1, page_size: 50, total: 1, items: [decision] } });
  const view = await createAsync(createElement(ObservabilityDecisionsPage, { projects: [], readJson }));
  assert.ok(text(view.root).includes("1 decisions in the window match the filters"));
  const row = rowsOf(view)[0];
  act(() => row.props.onKeyDown({ key: "Enter", target: "link", currentTarget: "row" }));
  assert.equal(stubs(view, "DecisionDrawer").length, 0);
  act(() => row.props.onKeyDown({ key: " ", target: "row", currentTarget: "row", preventDefault() {} }));
  act(() => stubs(view, "DecisionDrawer")[0].props.onOpenRun("run-1"));
  act(() => stubs(view, "RunDrawer")[0].props.onClose());
  assert.equal(stubs(view, "DecisionDrawer")[0].props.decisionId, "d1");
  await act(async () => button(view, "Show all").props.onClick());
  assert.equal(window.location.search, "?tab=observabilityDecisions");
  assert.ok(!calls.at(-1).url.includes("policy_id"));
});

test("a failed export keeps the audit list and exports the same filters again", async () => {
  const exports = [];
  const fetch = async (url) => { exports.push(url); return { ok: false, status: 503 }; };
  const { ObservabilityAuditPage } = loadStubbed(`${OB}/ObservabilityAuditPage.tsx`, ["/SettingsDrawer"], { window: browser(), fetch });
  const item = { id: "a1", time: null, actor: "Ann", change: "user.created", object: null, category: "users", ip_address: null, details: {} };
  const { readJson } = jsonRoutes({ "/api/v1/observability/audit?": { window_days: 30, categories: ["users"], page: 1, page_size: 50, total: 1, items: [item] } });
  const view = await createAsync(createElement(ObservabilityAuditPage, { projects: [], readJson }));
  await act(async () => button(view, "users").props.onClick());
  assert.ok(text(view.root).includes("1 change in the last 30 days · filtered"));
  await act(async () => button(view, "Export").props.onClick());
  assert.equal(rowsOf(view).length, 1);
  await act(async () => button(view, "Export again").props.onClick());
  assert.equal(exports.length, 2);
  assert.ok(exports.every((url) => url === "/api/v1/observability/audit/export?window_days=30&page=1&category=users"));
});

test("a failed compliance query never reads as 'no records'", async () => {
  let fail = true;
  const readJson = async (url) => {
    if (url.endsWith("/kinds")) return { event_types: [], workspaces: [], platform_admin: true };
    if (fail) throw new Error("down");
    return { records: [], next_cursor: null };
  };
  const { ComplianceAuditPage } = loadStubbed(`${OB}/ComplianceAuditPage.tsx`, ["/SettingsDrawer"], { window: browser() });
  const view = await createAsync(createElement(ComplianceAuditPage, { readJson }));
  assert.equal(alerts(view).length, 1);
  assert.ok(!text(view.root).includes("No compliance records match"));
  fail = false;
  await act(async () => button(view, "Try again").props.onClick());
  assert.ok(text(view.root).includes("No compliance records match these filters."));
});

test("a late cost report never replaces the one of the chosen grouping", async () => {
  const pending = [];
  const report = (label) => {
    const row = { key: "k", label, runs: 1, delivered: 1, pullRequests: 0, costUsd: 1, costPerDeliveredUsd: 1, seat: {} };
    return { days: 30, from: null, to: null, group: "workflow", rows: [row], totals: { ...row, key: "total" } };
  };
  const { OperationsCostsPage } = loadStubbed("admin/components/operations/OperationsCostsPage.tsx", ["./SeatUsageView", "/SeatCell", "/ChooseWorkspaceLine"],
    { window: browser() }, { "/operationsApi": { loadCosts: (query) => new Promise((resolve) => pending.push({ query, resolve })) },
      "./useSeatUsage": { useSeatUsage: () => ({ report: null, error: "", missing: true, reload() {} }) }, useActiveWorkspace: { useActiveWorkspace: () => ["w1"] } });
  const view = await createAsync(createElement(OperationsCostsPage, { projects: [{ id: "w1", name: "Harbor" }], isAdmin: true }));
  await act(async () => button(view, "Person").props.onClick());
  await settle(() => pending[1].resolve(report("Newest answer")));
  await settle(() => pending[0].resolve(report("Late answer")));
  assert.ok(text(view.root).includes("Newest answer") && !text(view.root).includes("Late answer"));
});

test("live: an opened run stays open when a refresh changes its state; the filter counts the listed runs", async () => {
  let state = "problem";
  const item = { id: "i1", title: "Item one", status: "running", problems: [] };
  const srv = server((call) => ({ status: 200, body: call.url.includes("/operations/live") ? { generated_at: "2026-01-01T10:00:00Z", counts: {},
    runs: [{ id: "r1", workflow_title: "Fix login", state, status: "running", items: [item] }, { id: "r2", workflow_title: "Quiet run", state: "working", items: [] }] } : {} }));
  const { OperationsLivePage } = load("admin/components/operations/OperationsLivePage.tsx", { fetch: srv.fetch });
  const view = await createAsync(createElement(OperationsLivePage, { projects: [{ id: "w1", name: "W", is_default: true }] }));
  await tick();
  await act(async () => button(view, "Needs attention1").props.onClick());
  assert.ok(text(view.root).includes("Fix login") && !text(view.root).includes("Quiet run"));
  await act(async () => button(view, "All runs2").props.onClick());
  state = "working";
  await act(async () => button(view, "Refresh").props.onClick());
  await tick();
  assert.ok(text(view.root).includes("Item one"), "still open");
  await act(async () => button(view, "Needs attention0").props.onClick());
  assert.ok(text(view.root).includes("No run needs attention."));
  act(() => view.unmount());
});

test("an approval shows what is asked before the decision; a recorded decision removes the buttons even if the status cannot be read", async () => {
  let reads = 0;
  const approval = { id: "a1", kind: "session", status: "pending", action: "Send the report", title: "Send report", offered_decisions: ["once", "deny"],
    session_id: "s1", payload: null };
  const srv = server((call) => (call.method === "POST" ? { status: 200, body: {} } : ++reads === 1 ? { status: 200, body: approval } : { status: 503, body: null }));
  const { ApprovalDetailPage } = load("features/approval/ApprovalDetailPage.tsx", { fetch: srv.fetch, window: browser("?approval=a1") });
  const view = await createAsync(createElement(ApprovalDetailPage, { projects: [] }));
  const page = text(view.root);
  assert.ok(page.indexOf("What was asked") < page.indexOf("Allow once"));
  await act(async () => byTestId(view, "approval-detail-approve")[0].props.onClick());
  await tick();
  assert.equal(byTestId(view, "approval-detail-decide").length, 0);
  assert.ok(text(view.root).includes("Your decision was recorded.") && text(view.root).includes("Send report"));
  assert.ok(byTestId(view, "approval-detail-link").length >= 1, "the way back stays");
});

test("an approval that cannot be reached offers a retry and a way out", async () => {
  const srv = server(() => ({ status: 503, body: null }));
  const { ApprovalDetailPage } = load("features/approval/ApprovalDetailPage.tsx", { fetch: srv.fetch, window: browser("?approval=a1") });
  const view = await createAsync(createElement(ApprovalDetailPage, { projects: [] }));
  await act(async () => button(view, "Try again").props.onClick());
  assert.equal(srv.calls.length, 2);
  assert.equal(all(view, "a")[0].props.href, "/chat");
});
