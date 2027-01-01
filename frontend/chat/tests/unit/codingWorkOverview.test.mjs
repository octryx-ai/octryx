// Run: node --import ./tests/unit/register-ts.mjs --test tests/unit/codingWorkOverview.test.mjs
//
// Coding › Sessions as jobs: one card per Work item with all its runs, why it waits for a person, and only recorded
// cost and runtime. Requests are stubs; nothing on the overview may start or restart an agent.
import assert from "node:assert/strict";
import fs from "node:fs";
import { test } from "node:test";

import { buildCodingSessionSummary } from "../../src/chat/coding/codingSessionModel.ts";
import { workJobFacts } from "../../src/chat/coding/workOverview/workJobFacts.ts";
import { workJobs } from "../../src/chat/coding/workOverview/workJobs.ts";
import { loadWithRequests } from "./codingChangesSupport.mjs";
import { act, flush, load, noop, render, text } from "./renderGuardHarness.mjs";

const Null = () => null;
const item = (id, extra = {}) => ({ id, source_key: id.toUpperCase(), title: `Item ${id}`, description: "", source_type: "platform",
  source_instance: "main", source_status: "Open", work_state: "planning", sync_state: "imported", labels: [], source_fields: {}, ...extra });
const plan = (id, status = "approved") => ({ id: `plan-${id}`, work_item_id: id, version: 1, status, planned_files: [], open_questions: [],
  validation_plan: [], required_approvals: [], proposed_branches: [], affected_repositories: [{ repository_name: "core" }, { repository_name: "web" }] });
const run = (id, extra = {}) => ({ id, status: "active", run_status: "running", agent_type: "coding", chat_url: `/chat?session_id=${id}`,
  started_at: "2026-10-01T08:00:00Z", ...extra });
const session = (id, { plans = [], ...input } = {}, extra = {}) =>
  buildCodingSessionSummary({ item: item(id, extra), changePlans: plans, ...input });
const usage = (cost, events = 1) => ({ events, cost });
const detail = (id, { cost = usage("0.42"), bySession = [], runtime = "local", plans = [] } = {}) => ({
  workItem: item(id), changePlans: plans, changeUnits: [], reviewerPayload: null, stateEvents: [], reviewEventsPayload: null, auditReport: null,
  cicdPipelineTraces: null, cicdFindings: null,
  pipelineTrace: { work_item_id: id, stages: [], available_configs: [], run: { summary: runtime ? { execution_context: { runtime } } : {}, stages: [] } },
  observability: { work_item_id: id, summary: {}, usage: { total: cost, by_session: bySession }, tools: { by_name: [] } },
});
const reasonOf = (value) => workJobs([value])[0].waiting?.reason ?? null;

test("sessions of one Work item are one job and every run stays, newest first", () => {
  const first = session("a", { agentSessions: [run("r1"), run("r2", { started_at: "2026-10-02T08:00:00Z", restart: true })] });
  const again = session("a", { agentSessions: [run("r2"), run("r3", { started_at: "2026-10-03T08:00:00Z" })] });
  const sameTitle = session("b", {}, { title: "Item a" });
  const jobs = workJobs([first, again, sameTitle]);
  assert.deepEqual(jobs.map((job) => job.id), ["a", "b"], "an equal title never joins two Work items");
  assert.deepEqual(jobs[0].runs.map((entry) => entry.id), ["r3", "r2", "r1"]);
});

test("each waiting reason comes from a recorded state, and waiting jobs lead", () => {
  assert.equal(reasonOf(session("a", { plans: [plan("a", "ready_for_review")] })), "plan_review");
  assert.equal(reasonOf(session("a", { plans: [plan("a", "needs_clarification")] })), "plan_questions");
  assert.equal(reasonOf(session("a", { plans: [plan("a")] })), "ready_to_start");
  assert.equal(reasonOf(session("a", { plans: [plan("a")], agentSessions: [run("r")] })), null);
  assert.equal(reasonOf(session("a", { plans: [plan("a")], agentSessions: [run("r", { run_status: "failed" })] })), "run_failed");
  assert.equal(reasonOf(session("a", { plans: [plan("a")], agentSessions: [run("r", { run_status: "needs_approval" })] })), "run_decision");
  assert.equal(reasonOf(session("a", { pullRequestUrls: ["https://scm.test/pr/1"] })), "review");
  assert.equal(reasonOf(session("a", { agentSessions: [run("r", { run_status: "failed" })] }, { work_state: "done" })), null, "ended work waits for nobody");
  assert.equal(reasonOf(session("a")), null);
  const order = workJobs([session("idle"), session("stuck", {}, { work_state: "blocked" })]).map((job) => job.id);
  assert.deepEqual(order, ["stuck", "idle"]);
});

test("a blocked job shows its first recorded blocker; without one nothing is invented", () => {
  const recorded = session("a", {}, { work_state: "blocked", source_fields: { blockers: [{ message: "Access is missing" }] } });
  assert.equal(workJobs([recorded])[0].waiting.recorded, "Access is missing");
  assert.equal(workJobs([session("a", {}, { work_state: "blocked" })])[0].waiting.recorded, null);
});

test("the next step links the exact plan only when its id is known", () => {
  const plans = [plan("a", "ready_for_review")];
  const review = { status: "missing", reason: "", planId: "plan-a", planVersion: 1 };
  assert.equal(workJobs([session("a", { plans, review })])[0].link.href, "/chat?area=work&work_item_id=a&change_plan_id=plan-a");
  assert.equal(workJobs([session("a", { plans })])[0].link.href, "/chat?area=work&work_item_id=a");
  assert.equal(workJobs([session("a", { plans: [plan("a")] })])[0].link, null, "starting stays in the session, behind its own controls");
});

test("cost and runtime are facts of the job's own detail, or absent", () => {
  const job = session("a");
  const facts = workJobFacts(job, detail("a", { bySession: [{ session_id: "r1", ...usage("0.10") }, { session_id: "r2", ...usage("0", 0) }] }));
  assert.equal(facts.cost, "$0.42");
  assert.equal(facts.runtime, "local");
  assert.deepEqual([...facts.runCosts], [["r1", "$0.10"]]);
  assert.equal(workJobFacts(job, detail("a", { cost: usage("0", 0) })).cost, null, "a zero without usage is not a cost");
  assert.equal(workJobFacts(job, detail("a", { cost: usage("unknown") })).cost, null);
  assert.equal(workJobFacts(job, detail("a", { runtime: null })).runtime, null, "a missing runtime is never read as local");
  assert.equal(workJobFacts(job, detail("b")), null, "another job's detail shows nothing here");
  assert.equal(workJobFacts(job, null), null);
});

const buttons = (view) => view.root.findAll((node) => node.type === "button");
const named = (view, label) => buttons(view).find((node) => (node.props["aria-label"] ?? text(node)) === label);
const cards = (view) => view.root.findAll((node) => node.type === "article");
const waitingLines = (view) => view.root.findAll((node) => node.type === "p" && node.props["data-testid"] === "work-job-waiting");
const overviewProps = (extra = {}) => ({ sessions: [], selectedId: null, detail: null, detailLoading: false, needsMeOnly: false,
  onNeedsMeOnly: noop, onLoad: noop, onOpen: noop, ...extra });

test("a card reads at one glance in English and German, and only the selected job shows its cost", async () => {
  const i18n = load("i18n/index.ts");
  const { WorkOverview } = load("chat/coding/workOverview/WorkOverview.tsx", { index: i18n });
  const sessions = [
    session("a", { plans: [plan("a")], agentSessions: [run("r1"), run("r2", { started_at: "2026-10-02T08:00:00Z", restart: true, run_status: "failed" })] }),
    session("b", { plans: [plan("b")], agentSessions: [run("r3")] }),
  ];
  const view = await render(WorkOverview, overviewProps({ sessions, selectedId: "a",
    detail: detail("a", { bySession: [{ session_id: "r1", ...usage("0.10") }] }) }));
  const [selected, other] = cards(view).map(text);
  assert.match(selected, /Needs me: The latest agent run failed/);
  assert.match(selected, /Repositoriescore, web/);
  assert.match(selected, /Runs onLocal/);
  assert.match(selected, /Actual cost\$0\.42/);
  assert.match(selected, /Agent runs \(2\)Latest run.*failed.*restarted.*Earlier run.*\$0\.10/);
  assert.match(other, /Actual costNot loaded yet/);
  assert.doesNotMatch(other, /\$|Needs me/);
  assert.equal(cards(view)[0].props["aria-current"], "true");
  act(() => i18n.setLocale("de"));
  assert.match(text(cards(view)[0]), /Braucht mich: Der letzte Agentenlauf ist fehlgeschlagen/);
  assert.match(text(cards(view)[0]), /Läuft aufLokal/);
  assert.match(text(cards(view)[1]), /Tatsächliche KostenNoch nicht geladen/);
  act(() => view.unmount());
});

test("loading locks the button; a detail that could not be read says so and can be loaded again", async () => {
  const { WorkOverview } = load("chat/coding/workOverview/WorkOverview.tsx");
  const loaded = [];
  const props = overviewProps({ sessions: [session("a")], selectedId: "a", onLoad: (id) => loaded.push(id) });
  const busy = await render(WorkOverview, { ...props, detailLoading: true });
  assert.equal(named(busy, "Loading…: A").props.disabled, true);
  act(() => busy.unmount());
  const failed = await render(WorkOverview, props);
  assert.match(text(cards(failed)[0]), /Actual costNot available/);
  act(() => named(failed, "Load details again: A").props.onClick());
  assert.deepEqual(loaded, ["a"]);
  act(() => failed.unmount());
});

test("a failed cost or runtime read is not available, not an empty record", async () => {
  const { WorkOverview } = load("chat/coding/workOverview/WorkOverview.tsx");
  const sessions = [session("a", { agentSessions: [run("r1")] })];
  const empty = detail("a", { cost: usage("0", 0), runtime: null });
  for (const [shown, runtime, cost] of [
    [empty, "Not reported", "No usage recorded"],
    [{ ...empty, observability: null }, "Not reported", "Not available"],
    [{ ...empty, pipelineTrace: null }, "Not available", "No usage recorded"],
  ]) {
    const view = await render(WorkOverview, overviewProps({ sessions, selectedId: "a", detail: shown }));
    const card = text(cards(view)[0]);
    assert.ok(card.includes(`Runs on${runtime}`), card);
    assert.ok(card.includes(`Actual cost${cost}`), card);
    act(() => view.unmount());
  }
});

test("the Needs me filter keeps only waiting jobs and says when there are none", async () => {
  const { WorkOverview } = load("chat/coding/workOverview/WorkOverview.tsx");
  const stuck = session("stuck", {}, { work_state: "blocked" });
  const view = await render(WorkOverview, overviewProps({ sessions: [session("idle"), stuck], needsMeOnly: true }));
  assert.equal(cards(view).length, 1);
  assert.equal(waitingLines(view).length, 1);
  assert.equal(named(view, "Needs me (1)").props["aria-pressed"], true);
  act(() => view.unmount());
  const none = await render(WorkOverview, overviewProps({ sessions: [session("idle")], needsMeOnly: true }));
  assert.match(text(none.root), /No job in this list waits for a person\./);
  act(() => none.unmount());
});

async function openPage(search = "?area=coding&coding_view=sessions", down = { list: false, details: false }) {
  const calls = { list: 0, details: [], starts: 0 };
  const window = {
    location: { search, href: `https://app.test/chat${search}` },
    history: { state: null, replaceState: (_state, _title, next) => { window.location.href = String(next); } },
    localStorage: { getItem: () => null, setItem: noop, removeItem: noop },
    addEventListener: noop, removeEventListener: noop, dispatchEvent: () => true,
  };
  const { CodingAreaWorkspace } = loadWithRequests("CodingAreaWorkspace.tsx", {
    "./codingApi": {
      loadCodingWorkspaceData: async () => {
        calls.list += 1;
        if (down.list) throw new Error("List is down");
        return { items: [item("a"), item("b")], repositoryProfiles: [], sessionCandidates: ["a", "b"].map((id) => ({ work_item: item(id),
          change_plans: [plan(id)], change_units: [], state_events: [], agent_sessions: [], pull_requests: [], review_summary: null })) };
      },
      loadCodingSessionDetail: async (id) => {
        calls.details.push(id);
        if (down.details) throw new Error("Detail is down");
        return detail(id, { plans: [plan(id)] });
      },
      startCodingAgentExecution: async () => { calls.starts += 1; return {}; },
    },
    "/work/workCodingApi": {},
    "/useActiveWorkspace": { useActiveWorkspace: () => ["w1", noop] },
    "/CodingSessionDetail": { CodingSessionDetail: ({ session: shown }) => `detail of ${shown.id}` },
    "/CodingAreaSidebar": { CodingAreaSidebar: Null },
    "/CodingConfigurePages": { CodingConfigurePages: Null },
    "/CodingSessionStartDialog": { CodingSessionStartDialog: Null },
    "/layout/LoadingState": { LoadingState: Null },
  }, { window, URL });
  const view = await render(CodingAreaWorkspace, {});
  await flush();
  const click = async (label) => { await act(async () => { named(view, label).props.onClick(); }); await flush(); await flush(); };
  return { view, calls, window, click };
}

test("on the page, loading a job reads one detail, opening it keeps the selection, and nothing starts", async () => {
  const { view, calls, window, click } = await openPage();
  assert.equal(cards(view).length, 2, "without a session in the address the page opens with the overview");
  assert.deepEqual(calls.details, ["a"], "no detail is read per card");
  assert.equal(new URL(window.location.href).searchParams.get("work_item_id"), null);
  await click("Load details: B");
  assert.deepEqual(calls.details, ["a", "b"]);
  assert.equal(new URL(window.location.href).searchParams.get("work_item_id"), "b");
  assert.match(text(cards(view)[1]), /Actual cost\$0\.42/);
  await click("Open session: B");
  assert.match(text(view.root), /detail of b/);
  assert.deepEqual(calls.details, ["a", "b"], "opening the loaded job reads nothing again");
  await click("Work overview");
  assert.equal(cards(view)[1].props["aria-current"], "true");
  await click("Load details again: B");
  assert.deepEqual(calls.details, ["a", "b", "b"]);
  assert.deepEqual([calls.list, calls.starts], [1, 0]);
  act(() => view.unmount());
});

test("a detail error leaves with the next successful detail read, of the same job or another", async () => {
  for (const next of ["Load details again: A", "Load details: B"]) {
    const down = { list: false, details: true };
    const { view, click } = await openPage(undefined, down);
    await flush();
    assert.match(text(view.root), /Detail is down/);
    await click("Load details again: A");
    assert.match(text(view.root), /Detail is down/, "a retry that fails says so again");
    down.details = false;
    await click(next);
    assert.doesNotMatch(text(view.root), /Detail is down/);
    act(() => view.unmount());
  }
});

test("a detail read does not clear the error of the session list", async () => {
  const down = { list: false, details: false };
  const { view, click } = await openPage(undefined, down);
  down.list = true;
  await click("Refresh");
  assert.match(text(view.root), /List is down/);
  await click("Load details: B");
  assert.match(text(view.root), /List is down/);
  act(() => view.unmount());
});

test("an address that names a session opens it in the session list", async () => {
  const { view } = await openPage("?area=coding&coding_view=sessions&work_item_id=b");
  assert.equal(cards(view).length, 0);
  assert.match(text(view.root), /detail of b/);
  assert.equal(named(view, "Session list").props["aria-pressed"], true);
  act(() => view.unmount());
});

test("the overview's styles use theme tokens and touch-size controls on phones", () => {
  const css = fs.readFileSync(new URL("../../src/chat/coding/workOverview/workOverview.css", import.meta.url), "utf8");
  assert.match(css, /@media \(max-width: 760px\)[\s\S]*min-height: var\(--ds-control-touch\)/);
  assert.doesNotMatch(css, /#[0-9a-f]{3,8}\b|rgba?\(/i);
});
