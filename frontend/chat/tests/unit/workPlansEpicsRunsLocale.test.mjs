// Run: node --import ./tests/unit/register-ts.mjs --test tests/unit/workPlansEpicsRunsLocale.test.mjs
//
// Work › Plans, Epics and Runs: English by default, German at once when the language changes, recorded data never
// translated, the next step from recorded facts only, and a refresh button that can be named and never doubles a read.
import assert from "node:assert/strict";
import { afterEach, test } from "node:test";

import * as i18n from "../../src/i18n/index.ts";
import { readEpicProgress } from "../../src/chat/work/epicViewModel.ts";
import { act, box, flush, load, noop, render, text } from "./renderGuardHarness.mjs";

const byTestId = (root, id) => root.findAll((node) => typeof node.type === "string" && node.props?.["data-testid"] === id);
const byType = (root, type) => root.findAll((node) => node.type === type);
const buttonNamed = (root, label) => byType(root, "button").find((node) => text(node) === label);
const refreshButton = (root) => byType(root, "button").find((node) => node.props.className?.includes("work-list-refresh"));
const hrefs = (root) => byType(root, "a").map((node) => node.props.href);
const german = () => act(async () => i18n.setLocale("de"));

const browser = () => ({
  location: { search: "", pathname: "/chat" }, history: { state: null, replaceState: noop },
  localStorage: { getItem: () => null, setItem: noop }, sessionStorage: { getItem: () => null, setItem: noop, removeItem: noop },
  addEventListener: noop, removeEventListener: noop, dispatchEvent: () => true, setTimeout, clearTimeout,
});
// Every module shares the one language store of this test.
const page = (path, stubs) => load(path, { index: i18n, LoadingState: { LoadingState: box("loading") }, ...stubs },
  { window: browser(), performance });

afterEach(() => i18n.setLocale("en"));

// ---- Runs --------------------------------------------------------------------------------------

const RUNS = [
  { id: "aaaaaaaa-1", title: "Fix login", status: "waiting", workflow_key: "bug-fix", session_id: "s1", cost: 1.5, step: { title: "Review" } },
  { id: "bbbbbbbb-2", title: "Write docs", status: "failed", workflow_key: "docs", session_id: "s2", cost: 0.25,
    created_at: "2026-10-03T08:00:00Z", stop_reason: "No device answered" },
];

const runsPage = (readJson) => page("chat/work/WorkRunsPage.tsx", {
  chatApiClient: { readJson }, SeatCell: { SeatCell: () => null }, RunTokens: { RunTokensPanel: box("tokens") },
  workAccess: { useCanManageWork: () => true },
}).WorkRunsPage;

test("Runs switch to German in place; titles, steps, reasons and addresses stay as recorded", async () => {
  const view = await render(runsPage(async () => ({ runs: RUNS })), { projectId: "p1" });
  const { root } = view;
  assert.equal(text(byType(root, "h2")[0]), "Waiting for you · 1");
  assert.equal(text(byTestId(root, "work-runs-states")[0]), "Recorded state:1 Needs you1 Failed");
  const before = hrefs(root);

  await german();
  assert.equal(text(byType(root, "h2")[0]), "Wartet auf Sie · 1");
  assert.equal(text(byTestId(root, "work-runs-states")[0]), "Erfasster Stand:1 Wartet auf Sie1 Fehlgeschlagen");
  assert.deepEqual(byType(root, "th").map(text).slice(0, 5), ["Lauf", "Workflow", "Schritt", "Ergebnis", "API-Kosten"]);
  assert.ok(buttonNamed(root, "Tokens"));
  for (const recorded of ["Fix login", "Review · Wartet", "Write docs", "No device answered", "Entscheidung öffnen"]) {
    assert.ok(text(root).includes(recorded), recorded);
  }
  assert.equal(byType(root, "time").length, 1, "the start is still a machine-readable time");
  assert.equal(text(byTestId(root, "work-runs-total")[0]), "API-Kosten dieser 2 Läufe: $1.75.");
  assert.deepEqual(hrefs(root), before, "no address depends on the language");
  act(() => view.unmount());
});

test("a failed Runs read is worded in the chosen language and is never the empty state", async () => {
  i18n.setLocale("de");
  const answers = [{}, { runs: [] }];
  const view = await render(runsPage(async () => answers.shift()), { projectId: "p1" });
  const alert = byTestId(view.root, "work-runs-error")[0];
  assert.equal(alert.props.role, "alert");
  assert.match(text(alert), /Die Läufe konnten nicht geladen werden\./);
  assert.doesNotMatch(text(view.root), /Noch keine Läufe/);
  await act(async () => buttonNamed(view.root, "Erneut laden").props.onClick());
  await flush();
  assert.match(text(view.root), /Noch keine Läufe/);
  act(() => view.unmount());
});

test("the refresh button has a name, reads again once, and stays focusable while it reads", async () => {
  let calls = 0;
  let finish;
  const Page = runsPage(() => {
    calls += 1;
    return calls === 1 ? Promise.resolve({ runs: RUNS }) : new Promise((resolve) => { finish = resolve; });
  });
  const view = await render(Page, { projectId: "p1" });
  assert.equal(refreshButton(view.root).props["aria-label"], "Refresh runs");
  assert.equal(byType(refreshButton(view.root), "svg")[0].props["aria-hidden"], "true");
  await act(async () => refreshButton(view.root).props.onClick());
  assert.equal(calls, 2);
  assert.equal(refreshButton(view.root).props["aria-busy"], true);
  assert.equal(refreshButton(view.root).props.disabled, undefined, "a disabled button would drop the focus");
  await act(async () => refreshButton(view.root).props.onClick());
  assert.equal(calls, 2, "a second press while reading changes nothing");
  await act(async () => finish({ runs: RUNS }));
  await flush();
  assert.equal(refreshButton(view.root).props["aria-busy"], undefined);
  act(() => view.unmount());
});

test("inside Work the list's refresh reloads the whole page, not the runs on their own", async () => {
  let calls = 0;
  let refreshed = 0;
  const Page = runsPage(async () => { calls += 1; return { runs: RUNS }; });
  const view = await render(Page, { projectId: "p1", onRefresh: () => { refreshed += 1; } });
  await act(async () => refreshButton(view.root).props.onClick());
  assert.deepEqual([refreshed, calls], [1, 1]);
  act(() => view.unmount());
});

test("without runs the page leads to the work items and to a new chat of the Workspace", async () => {
  let opened = 0;
  const view = await render(runsPage(async () => ({ runs: [] })), { projectId: "p 1", onOpenWorkItems: () => { opened += 1; } });
  assert.deepEqual(hrefs(view.root), ["/chat?new=true&project_id=p%201"]);
  await act(async () => buttonNamed(view.root, "Open work items").props.onClick());
  assert.equal(opened, 1);
  await german();
  assert.ok(buttonNamed(view.root, "Vorgänge öffnen"));
  assert.equal(text(byType(view.root, "a")[0]), "Neuen Chat öffnen");
  act(() => view.unmount());
});

test("a run label without a German name stays as it is", () => {
  const { runLabelText } = page("chat/work/workRunsStatusText.ts", {});
  assert.equal(runLabelText("de", "Paused"), "Pausiert");
  assert.equal(runLabelText("de", "A label nobody translated"), "A label nobody translated");
  assert.equal(runLabelText("en", "Paused"), "Paused");
});

// ---- Epics -------------------------------------------------------------------------------------

const story = (id, lane, extra = {}) => ({ id, key: id.toUpperCase(), title: `Title ${id}`, issue_type: "Story", url: "", work_state: "",
  source_status: "", lane, reason: "", checks: null, needs_you: false, run: null, pull_request: null, tasks: [], tasks_done: 0, ...extra });
const epicPayload = (stories, done = 0) => ({
  epic: { id: "e1", key: "OPS-1", title: "Checkout", url: "", work_state: "", source_status: "" },
  summary: { done, in_review: 0, in_progress: 0, open: stories.length - done, total: stories.length, needs_you: 0 }, stories,
});

test("the epic's next step is what waits, then failed checks, then done; otherwise none is claimed", () => {
  const { epicNextStep } = page("chat/work/workEpicsText.ts", {});
  const next = (stories, done) => epicNextStep(readEpicProgress(epicPayload(stories, done)));
  const failed = story("s1", "in_review", { checks: "failed" });
  const waiting = story("s2", "in_progress", { needs_you: true });
  assert.deepEqual([next([failed, waiting]).kind, next([failed, waiting]).row.id], ["needs_you", "s2"]);
  assert.deepEqual([next([failed]).kind, next([failed]).row.id], ["checks_failed", "s1"]);
  assert.equal(next([story("s3", "done")], 1).kind, "all_done");
  assert.equal(next([story("s4", "open")]), null);
  assert.equal(next([]), null);
});

test("Epics name the next step and switch to German; the story opens by its own id", async () => {
  const payload = epicPayload([story("s2", "in_progress", { needs_you: true })]);
  const opened = [];
  const items = [{ id: "e1", source_key: "OPS-1", title: "Checkout", issue_type: "epic" }, { id: "s2", source_key: "S2", title: "Title s2", issue_type: "story" }];
  const { WorkEpicsPage } = page("chat/work/WorkEpicsPage.tsx", { chatApiClient: { readJson: async () => payload } });
  const view = await render(WorkEpicsPage, { items, onOpenItem: (entry) => opened.push(entry.id) });
  const next = () => byTestId(view.root, "work-epics-next")[0];
  assert.equal(text(next()), "Next, waiting for you:S2 · Title s2");
  assert.match(text(view.root), /Observed, not planned/);
  assert.equal(refreshButton(view.root).props["aria-label"], "Refresh epic");

  await german();
  assert.equal(text(next()), "Als Nächstes, wartet auf Sie:S2 · Title s2");
  assert.match(text(view.root), /Beobachtet, nicht geplant/);
  assert.match(text(view.root), /OPS-1 · Checkout/);
  await act(async () => byType(next(), "button")[0].props.onClick());
  assert.deepEqual(opened, ["s2"]);
  act(() => view.unmount());
});

test("without an epic the page offers to create one in chat; only a Work manager is led to Intake", async () => {
  for (const allowed of [true, false]) {
    let intake = 0;
    const { WorkEpicsPage } = page("chat/work/WorkEpicsPage.tsx", {
      chatApiClient: { readJson: noop }, workAccess: { useCanManageWork: () => allowed },
    });
    const view = await render(WorkEpicsPage, { items: [], onOpenItem: noop, workspaceId: "p1", onOpenIntake: () => { intake += 1; } });
    assert.deepEqual(hrefs(view.root), ["/chat?new=true&project_id=p1"]);
    const open = buttonNamed(view.root, "Import through Intake");
    assert.equal(Boolean(open), allowed);
    if (open) await act(async () => open.props.onClick());
    assert.equal(intake, allowed ? 1 : 0);
    act(() => view.unmount());
  }
});

// ---- Plans -------------------------------------------------------------------------------------

const summary = (id, status) => ({
  id, work_item_id: "item-1", version: 2, status, title: `Plan ${id}`, workflow_id: null, supersedes_plan_id: null, plan_type: null,
  open_questions_count: 0, acceptance_criteria_count: 0, change_unit_count: 0, created_by: "u1", created_by_name: "Ada Planner",
  decided_by: null, created_at: "2026-10-01T12:00:00", updated_at: "2026-10-01T12:00:00", decided_at: null, approved_at: null,
  work_item: { id: "item-1", source_key: "OPS-7", title: "Faster search", project_id: "p1", work_state: "planning", source_url: null },
});

test("the plan list shows state and next step in both languages and keeps recorded names", async () => {
  const { WorkPlanList } = page("chat/work/WorkPlanList.tsx", {});
  const answer = { items: [summary("plan-a", "ready_for_review"), summary("plan-b", "legacy_hold")], next_cursor: null,
    status_counts: { ready_for_review: 1, legacy_hold: 1 } };
  const view = await render(WorkPlanList, { mode: "plans", reloadKey: 0, selectedPlanId: null, onOpenPlan: noop, load: async () => answer });
  const row = (index) => text(byType(view.root, "tr")[index + 1]);
  assert.match(row(0), /Next: a reviewer decides/);
  assert.doesNotMatch(row(1), /Next:/, "no next step is guessed for an unknown status");

  await german();
  assert.deepEqual(byType(view.root, "th").map(text).slice(0, 3), ["Vorgang", "Plan", "Status"]);
  for (const part of ["OPS-7", "Faster search", "Plan plan-a", "Ada Planner", "Wartet auf Prüfung", "Nächster Schritt: Prüfer entscheidet"]) {
    assert.ok(row(0).includes(part), part);
  }
  assert.match(row(1), /legacy hold/, "an unknown status reads as recorded");
  act(() => view.unmount());
});

const fullPlan = (id, version, status) => ({
  id, work_item_id: "item-1", workflow_id: null, supersedes_plan_id: null, version, status, title: `Plan ${id}`,
  understood_request: `Request of ${id}`, assumptions: [], open_questions: [], affected_repositories: [], change_units: [],
  proposed_branches: [], planned_files: [], validation_plan: [], security_risks: [], reviewer_recommendations: [],
  required_approvals: [], expected_prs: [], rollback_plan: "", trace_refs: [], evidence: {}, source_sync_preview: {},
  created_by: "u1", created_at: "2026-10-01T12:00:00", updated_at: "2026-10-01T12:00:00",
});

test("plans that could not be read are not reported as missing; a German decision sends the same request", async () => {
  let failing = true;
  const decisions = [];
  const { WorkChangePlans } = page("chat/work/WorkChangePlans.tsx", { workChangePlanApi: {
    loadWorkItemChangePlans: async () => {
      if (failing) throw new Error("Service unavailable");
      return [fullPlan("plan-v2", 2, "ready_for_review")];
    },
    decideWorkChangePlan: async (args) => { decisions.push(args); return {}; },
  } });
  const view = await render(WorkChangePlans, { item: { id: "item-1" }, workflows: [] });
  assert.match(text(view.root), /Change Plans not loaded/);
  assert.match(text(view.root), /Service unavailable/);
  assert.doesNotMatch(text(view.root), /No Change Plan/);

  failing = false;
  await act(async () => buttonNamed(view.root, "Try again").props.onClick());
  await flush();
  assert.match(text(byTestId(view.root, "change-plan-basis")[0]), /^Planned, not observed/);

  await german();
  assert.match(text(byTestId(view.root, "change-plan-basis")[0]), /^Geplant, nicht beobachtet/);
  assert.match(text(view.root), /Request of plan-v2/);
  await act(async () => buttonNamed(view.root, "v2 freigeben").props.onClick());
  assert.deepEqual(decisions.map(({ changePlanId, action, reason, targetState }) => [changePlanId, action, reason, targetState]),
    [["plan-v2", "approve", "Approved from Work Item detail.", "approved"]]);
  act(() => view.unmount());
});
