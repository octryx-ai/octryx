import assert from "node:assert/strict";
import { test } from "node:test";
import { createElement } from "react";
import * as i18n from "../../src/i18n/index.ts";
import { act, byTestId, text } from "./settingsRenderHarness.mjs";
import { createAsync } from "./adminGuardRenderers.mjs";
import { loadStubbed, stubs } from "./adminGuardStubLoader.mjs";
import { button } from "./adminGuardTreeReaders.mjs";

const localized = (path, omitted = [], mocks = {}) =>
  loadStubbed(path, omitted, {}, { "/i18n/index": i18n, ...mocks });
const speak = (locale) => act(() => i18n.setLocale(locale));
const dispose = (view) => { act(() => view.unmount()); speak("en"); };

test("overview never calls an unmonitored system healthy and switching languages does not reload it", async () => {
  const { ObservabilityOverviewPage } = localized("admin/components/observability/ObservabilityOverviewPage.tsx", [],
    { adminNavigation: { useAdminNavigation: () => ({ openAdminTab() {} }) } });
  let reads = 0;
  const readJson = async () => {
    reads++;
    return {
      checked_at: "2026-04-02T10:11:00Z",
      attention: [{ title: "Worker 17", cause: "Queue full", severity: "attention", age: "2 h", label: "waiting",
        action: "Open", link: { tab: "observabilityHealth" } }],
      health: { summary: { disabled: 1, failing: 0, degraded: 0, unknown: 0, ok: 0 }, strip: [] },
      spend: { since: "2026-04-01", priced_coverage: null, month_spend: 0 }, decisions_today: { total: 0, by_outcome: {} },
    };
  };
  const view = await createAsync(createElement(ObservabilityOverviewPage, { readJson, projects: [] }));
  try {
    assert.match(text(view.root), /No active checks/);
    assert.doesNotMatch(text(view.root), /✓ OK/);
    speak("de");
    assert.match(text(view.root), /Handlungsbedarf.*Worker 17.*Queue full.*Keine aktiven Prüfungen/s);
    assert.equal(button(view, "Aktualisieren").props.title, "Aktualisieren");
    assert.equal(reads, 1);
    await act(async () => button(view, "Aktualisieren").props.onClick());
    assert.equal(reads, 2);
  } finally { dispose(view); }
});

test("health fixes, audit categories and REST call states read in the chosen language; unknown names stay as sent", async () => {
  const { openFixText, healthName } = await import("../../src/admin/components/observability/healthText.ts");
  const { auditCategoryLabel } = await import("../../src/admin/components/observability/auditModel.ts");
  const { callStatus } = await import("../../src/admin/components/restApis/restCallsModel.ts");
  const refused = { status: "refused", failure_category: "no_connection" };
  assert.equal(openFixText("Runtime → Providers"), "Open Runtime → Providers");
  assert.equal(auditCategoryLabel("Access & identity"), "Access & identity");
  assert.deepEqual([callStatus(refused).label, callStatus(refused).hint], ["Refused", "No connection"]);
  speak("de");
  try {
    assert.equal(openFixText("Runtime → Providers"), "Laufzeit → Anbieter öffnen");
    assert.equal(healthName("Team A"), "Team A");
    assert.equal(auditCategoryLabel("Access & identity"), "Zugriff und Identität");
    assert.deepEqual([callStatus(refused).label, callStatus(refused).hint], ["Abgelehnt", "Keine Verbindung"]);
  } finally { speak("en"); }
});

test("a platform stop requires the separate confirmation even when the reason survives a language change", async () => {
  const stops = [];
  const { EmergencyStopPanel } = localized("admin/components/operations/EmergencyStop.tsx", ["/SidePanel", "/DataTable", "/TimeText"], {
    "/operationsApi": { loadStopPreview: async () => ({ runs: [], jobs: [] }), emergencyStop: async (...args) => stops.push(args) },
    "/useConfirmAction": { useConfirmAction: () => ({}) },
  });
  const view = await createAsync(createElement(EmergencyStopPanel, { label: "Stop", workspaceId: "", onStopped() {}, onClose() {} }));
  const field = (name) => byTestId(view, "ops-stop-" + name)[0];
  try {
    act(() => field("reason").props.onChange({ target: { value: "Pause tasks" } }));
    speak("de");
    assert.equal(field("reason").props.value, "Pause tasks");
    assert.equal(field("confirm").props.disabled, true);
    assert.match(text(view.root), /Ja, gesamte Plattform stoppen/);
    await act(async () => field("confirm").props.onClick());
    assert.deepEqual(stops, []);
    act(() => field("platform-confirm").props.onChange({ target: { checked: true } }));
    await act(async () => field("confirm").props.onClick());
    assert.deepEqual(stops, [["", "Pause tasks"]]);
  } finally { dispose(view); }
});

test("failed approval lookup remains visible and retry only offers the permitted action", async () => {
  let checks = 0;
  const { WorkflowRunsSection } = localized("admin/components/observability/WorkflowRunsSection.tsx", ["./obUi"]);
  const readJson = async (path) => {
    if (path.includes("?")) return { runs: [{ id: "r1", title: "Check 1", status: "waiting", waiting_kind: "awaiting_approval" }] };
    if (++checks === 1) throw new Error("Unavailable");
    return { run: { actions: [{ key: "reject", label: "Reject" }, { key: "cancel", label: "Cancel" }] } };
  };
  const view = await createAsync(createElement(WorkflowRunsSection, { readJson }));
  try {
    await act(async () => button(view, "Decide").props.onClick());
    assert.equal(text(view.root.findByProps({ role: "alert" })), "Unavailable");
    speak("de");
    await act(async () => button(view, "Entscheiden").props.onClick());
    assert.match(text(view.root), /Ablehnen/);
    assert.doesNotMatch(text(view.root), /Genehmigen|Cancel|Unavailable/);
  } finally { dispose(view); }
});

const DECISION = { id: "d1", time: null, outcome: "approved", gate: "cedar", action: "a", what: "Task 1", who: "Ann", decided_by: "Cleo",
  workspace_id: null, workspace_name: null, rule: null, reason: null, mode: "enforce", run_key: null, approval_id: null };

test("a platform-level decision names who decided and where in the chosen language", async () => {
  const { ObservabilityDecisionsPage } = localized("admin/components/observability/ObservabilityDecisionsPage.tsx", ["./DecisionDrawer", "./RunDrawer"]);
  const readJson = async (path) => path.includes("/today") ? { by_outcome: {}, total: 0, allowed: 0 }
    : { window_hours: 168, page: 1, page_size: 50, total: 1, items: [DECISION] };
  const view = await createAsync(createElement(ObservabilityDecisionsPage, { projects: [], readJson }));
  const where = () => text(view.root.findAll((node) => node.type === "td")[3]);
  try {
    assert.equal(where(), "Approved by Cleo · global");
    speak("de");
    assert.equal(where(), "Genehmigt von Cleo · plattformweit");
  } finally { dispose(view); }
});

test("the decision drawer words the place and the approval lifecycle in German", async () => {
  const { DecisionDrawer } = localized("admin/components/observability/DecisionDrawer.tsx", ["/SettingsDrawer"],
    { "/adminNavigation": { useAdminNavigation: () => ({ openAdminTab() {} }) } });
  const readJson = async () => ({ ...DECISION, run_exists: false, content: null, obligation: null,
    lifecycle: [{ ...DECISION, id: "d0", outcome: "needs_approval", decided_by: null }, DECISION] });
  const view = await createAsync(createElement(DecisionDrawer, { decisionId: "d1", readJson, onClose() {}, onOpenRun() {} }));
  try {
    speak("de");
    assert.match(text(view.root), /Cleo · plattformweit/);
    assert.match(text(view.root), /angefragt von Ann/);
    assert.doesNotMatch(text(view.root), /\bby\b|global/);
  } finally { dispose(view); }
});

test("usage rows translate their fixed words but never a budget's own name", async () => {
  const { ObservabilityUsagePage } = localized("admin/components/observability/ObservabilityUsagePage.tsx", [],
    { "/adminNavigation": { useAdminNavigation: () => ({ openAdminTab() {} }) } });
  const readJson = async () => ({
    window: "month", since: "2026-04-01T00:00:00Z", until: "2026-04-02T00:00:00Z", unpriced_policy: "warn", daily: [],
    tiles: { spend: 1, priced_coverage: 1, unpriced_tokens: 0, platform_billed_tokens: 5, tokens: 5, cache_tokens: 0, active_users: 1 },
    by_model: [{ provider: "p1", model: "", tokens: 5, unpriced_tokens: 0, cost: 1, pricing: "priced" }], by_workspace: [], by_user: [],
    budgets: [
      { limit: "Monthly", scope: "platform", cap: 10, used: 9, percent: 90 },
      { limit: "Per request", scope: "platform", cap: 10, used: 1, percent: 10 },
      { limit: "Per session", scope: "platform", cap: null, used: 1, percent: null },
    ],
  });
  const view = await createAsync(createElement(ObservabilityUsagePage, { projects: [], readJson }));
  const rows = (table) => view.root.findAll((node) => node.type === "tbody")[table]
    .findAll((node) => node.type === "tr").map((row) => row.findAll((node) => node.type === "td").map(text));
  try {
    assert.equal(rows(0)[0][0], "unknownp1");
    assert.deepEqual(rows(3)[2], ["Per session", "platform", "off", "highest in window $1.00"]);
    speak("de");
    assert.equal(rows(0)[0][0], "unbekanntp1");
    const budgets = rows(3);
    assert.deepEqual(budgets.map((row) => row.slice(0, 2)), [["Monatlich", "platform"], ["Pro Anfrage", "Plattform"], ["Pro Sitzung", "Plattform"]]);
    assert.equal(budgets[2][2], "aus");
    assert.match(budgets[1][3], /^Höchstwert im Zeitraum /);
    assert.doesNotMatch(text(view.root), /highest in window|unknown/);
    assert.deepEqual(view.root.findAll((node) => node.props.role === "meter").map((node) => node.props["aria-label"]), ["90 % genutzt", "10 % genutzt"]);
  } finally { dispose(view); }
});

test("a member's problems keep their identifiers, selection and read-only scope in German", async () => {
  const { ProblemsView } = localized("features/problems/ProblemsView.tsx", ["/DataTable", "/SegmentedTabs", "/TimeText"], {
    "/useProblems": { useProblems: () => ({ loaded: { kind: "ok", list: { problems: [
      { kind: "run", key: "job:1", title: "Job 1", severity: "problem", count: 1 },
    ], counts: { problem: 1, attention: 0, byKind: { run: 1 } } }, filters: { kind: "run", severity: "" },
    ofKind: [], ofSeverity: [] } }) },
  });
  const view = await createAsync(createElement(ProblemsView, { scope: { kind: "workspace", workspaceId: "w1" }, initialKind: "run" }));
  try {
    speak("de");
    const table = stubs(view, "DataTable")[0].props;
    assert.equal(table.label, "Probleme");
    assert.equal(table.rowMenu, undefined);
    assert.equal(table.rows[0].title, "Job 1");
    const kinds = stubs(view, "SegmentedTabs")[0].props;
    assert.equal(kinds.value, "run");
    assert.equal(kinds.tabs.find((tab) => tab.key === "run").label, "Läufe");
  } finally { dispose(view); }
});
