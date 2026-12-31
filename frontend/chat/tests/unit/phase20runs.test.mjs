// Run: node --import ./tests/unit/register-ts.mjs --test tests/unit/phase20runs.test.mjs
// Work runs, run detail and coding sessions: repeats, honest load errors, filters and the way back.
import assert from "node:assert/strict";
import fs from "node:fs";
import { test } from "node:test";
import { createElement } from "react";
import { act, box, flush, load, noop, render, text } from "./renderGuardHarness.mjs";

const byTestId = (root, id) => root.findAll((node) => typeof node.type === "string" && node.props?.["data-testid"] === id);
const byType = (root, type) => root.findAll((node) => node.type === type);
const buttonNamed = (root, label) => byType(root, "button").find((node) => text(node) === label);

function browser(search = "?area=work&work_view=runs") {
  const storage = new Map();
  const location = { search, pathname: "/chat", href: `https://octryx.example/chat${search}`, assign: noop };
  return {
    storage,
    window: {
      location,
      history: { state: null, replaceState: (_state, _title, next) => {
        const url = new URL(next, location.href);
        location.href = url.toString();
        location.search = url.search;
      } },
      sessionStorage: { getItem: (key) => storage.get(key) ?? null, setItem: (key, value) => storage.set(key, String(value)),
        removeItem: (key) => storage.delete(key) },
      localStorage: { getItem: () => null, setItem: noop },
      addEventListener: noop, removeEventListener: noop, dispatchEvent: () => true, setTimeout, clearTimeout,
    },
  };
}

const RUNS = [
  { id: "aaaaaaaa-1", title: "Nightly check", status: "completed", workflow_key: "check", session_id: "s1",
    created_at: "2026-10-01T08:00:00Z", updated_at: "2026-10-01T09:00:00Z" },
  { id: "bbbbbbbb-2", title: "Nightly check", status: "failed", workflow_key: "check", session_id: "s2",
    created_at: "2026-10-03T08:00:00Z", updated_at: "2026-10-03T09:00:00Z",
    stop_reason: "The test environment did not answer in time, so no check could be recorded for this attempt." },
  { id: "cccccccc-3", title: "Write docs", status: "waiting", workflow_key: "docs", session_id: "s3",
    created_at: "2026-09-01T08:00:00Z", updated_at: "2026-10-04T08:00:00Z" },
];

function runsPage(readJson, env = browser()) {
  return load("chat/work/WorkRunsPage.tsx", {
    chatApiClient: { readJson }, LoadingState: { LoadingState: box("loading") }, SeatCell: { SeatCell: () => null },
    RunTokens: { RunTokensPanel: box("tokens") },
  }, { window: env.window }).WorkRunsPage;
}
const rowsOf = (root) => byType(root, "tr").slice(1);

test("a failed read never shows the empty state, and Load again reads the list again", async () => {
  let calls = 0;
  const Page = runsPage(async () => {
    calls += 1;
    if (calls === 1) throw new Error("Service unavailable");
    return { runs: [] };
  });
  const view = await render(Page, { projectId: "p1" });
  assert.match(text(byTestId(view.root, "work-runs-error")[0]), /Service unavailable/);
  assert.equal(byTestId(view.root, "work-runs-error")[0].props.role, "alert");
  assert.doesNotMatch(text(view.root), /No runs yet/);
  await act(async () => buttonNamed(view.root, "Load again").props.onClick());
  await flush();
  assert.equal(calls, 2);
  assert.match(text(view.root), /No runs yet/);
  assert.equal(byTestId(view.root, "work-runs-error").length, 0);
  act(() => view.unmount());
});

test("a malformed answer is an error, not an empty list", async () => {
  const view = await render(runsPage(async () => ({})), { projectId: "p1" });
  assert.equal(byTestId(view.root, "work-runs-error").length, 1);
  assert.doesNotMatch(text(view.root), /No runs yet/);
  act(() => view.unmount());
});

test("a failed refresh keeps the last list; another Workspace never shows it", async () => {
  let fail = false;
  const Page = runsPage(async () => {
    if (fail) throw new Error("Offline");
    return { runs: RUNS };
  });
  const view = await render(Page, { projectId: "p1", reloadKey: 1 });
  fail = true;
  await act(async () => view.update(createElement(Page, { projectId: "p1", reloadKey: 2 })));
  await flush();
  assert.equal(rowsOf(view.root).length, 3);
  assert.match(text(byTestId(view.root, "work-runs-error")[0]), /may be out of date/);
  await act(async () => view.update(createElement(Page, { projectId: "p2", reloadKey: 2 })));
  await flush();
  assert.equal(rowsOf(view.root).length, 0);
  act(() => view.unmount());
});

test("waiting runs lead, the rest follow by start, and repeats name start, run and unreported trigger", async () => {
  const view = await render(runsPage(async () => ({ runs: RUNS })), { projectId: "p1" });
  const names = rowsOf(view.root).map((row) => text(byType(row, "a")[0]));
  assert.deepEqual(names, ["Write docs", "Nightly check", "Nightly check"]);
  const repeats = byTestId(view.root, "work-runs-repeat").map(text);
  assert.equal(repeats.length, 2, "only runs that share a name and workflow carry the line");
  assert.match(repeats[0], /^Started 3 Oct 2026, .* · Run bbbbbbbb · Trigger not reported$/);
  assert.match(repeats[1], /^Started 1 Oct 2026, .* · Run aaaaaaaa · Trigger not reported$/);
  assert.match(text(view.root), /did not answer in time, so no check could be recorded for this attempt\./);
  act(() => view.unmount());
});

test("repeat details are accessible without a visible line, and the list carries no explanation", async () => {
  const view = await render(runsPage(async () => ({ runs: RUNS })), { projectId: "p1" });
  const details = byTestId(view.root, "work-runs-repeat");
  assert.equal(details.length, 2);
  assert.deepEqual(byTestId(view.root, "run-short-id").map(text), [" · bbbbbbbb", " · aaaaaaaa"]);
  for (const detail of details) {
    assert.equal(detail.props.className, "ds-visually-hidden");
    const link = byType(view.root, "a").find((node) => node.props["aria-describedby"] === detail.props.id);
    assert.equal(link.props.title, text(detail), "the run's own link carries the detail as tooltip and description");
  }
  assert.equal(new Set(details.map((detail) => detail.props.id)).size, 2);
  const single = byType(rowsOf(view.root)[0], "a")[0];
  assert.equal(single.props["aria-describedby"], undefined);
  assert.equal(byType(rowsOf(view.root)[1], "time").length, 1, "the Started column keeps the only visible time");
  assert.doesNotMatch(text(view.root), /Each row is one run/);
  act(() => view.unmount());
});

test("a repeated run without a chat keeps its details", async () => {
  const runs = RUNS.map((run) => ({ ...run, session_id: null }));
  const view = await render(runsPage(async () => ({ runs })), { projectId: "p1" });
  const details = byTestId(view.root, "work-runs-repeat").map(text);
  assert.equal(details.length, 2);
  assert.deepEqual(byTestId(view.root, "run-short-id").map(text), [" · bbbbbbbb", " · aaaaaaaa"]);
  for (const detail of details) assert.equal(byType(view.root, "span").filter((node) => node.props.title === detail).length, 1);
  act(() => view.unmount());
});

test("an unknown start stays unknown instead of showing the last update", async () => {
  const view = await render(runsPage(async () => ({ runs: [{ ...RUNS[0], created_at: null }] })), { projectId: "p1" });
  assert.equal(byType(view.root, "time").length, 0);
  act(() => view.unmount());
});

test("filters live in the address; opening a run marks it and keeps the way back", async () => {
  const env = browser("?area=work&work_view=runs&workspace_id=p1&runs_status=failed");
  const view = await render(runsPage(async () => ({ runs: RUNS }), env), { projectId: "p1" });
  assert.equal(rowsOf(view.root).length, 1);
  const link = byType(rowsOf(view.root)[0], "a")[0];
  assert.equal(link.props.href, "/chat?session_id=s2", "the chat address keeps its one parameter");
  await act(async () => link.props.onClick());
  assert.equal(new URLSearchParams(env.window.location.search).get("runs_at"), "bbbbbbbb-2");
  assert.equal(rowsOf(view.root)[0].props["aria-current"], "true");
  assert.equal(env.storage.get("octryx.runbar.open.bbbbbbbb-2"), "1", "the run opens with its details");
  const { runReturnHref } = load("chat/workflowRun/runReturnAddress.ts");
  const back = new URL(runReturnHref(env.window.sessionStorage, { id: "bbbbbbbb-2", project_id: "p1" }), "https://x");
  assert.deepEqual(Object.fromEntries(back.searchParams),
    { area: "work", work_view: "runs", workspace_id: "p1", runs_status: "failed", runs_at: "bbbbbbbb-2" });

  const status = byType(view.root, "select")[0];
  await act(async () => status.props.onChange({ target: { value: "running" } }));
  assert.match(text(view.root), /No run matches these filters/);
  assert.doesNotMatch(text(view.root), /No runs yet/);
  await act(async () => buttonNamed(view.root, "Clear filters").props.onClick());
  assert.equal(rowsOf(view.root).length, 3);
  assert.equal(new URLSearchParams(env.window.location.search).get("runs_status"), null);
  act(() => view.unmount());
});

test("without an origin a run leads back to Runs; stored text cannot redirect elsewhere", () => {
  const { runReturnHref } = load("chat/workflowRun/runReturnAddress.ts");
  const run = { id: "r1", project_id: "p1" };
  assert.equal(runReturnHref(null, run), "/chat?area=work&work_view=runs&workspace_id=p1&runs_at=r1");
  const href = runReturnHref({ getItem: () => "https://evil.example/?area=admin&next=x" }, run);
  assert.equal(href, "/chat?area=work&work_view=runs&workspace_id=p1&runs_at=r1");
});

test("the workflow definitions link follows the Work role", async () => {
  const access = (allowed) => ({ useCanManageWork: () => allowed });
  for (const allowed of [true, false]) {
    const { WorkRunsPage } = load("chat/work/WorkRunsPage.tsx", {
      chatApiClient: { readJson: async () => ({ runs: RUNS }) }, workAccess: access(allowed), SeatCell: { SeatCell: () => null },
      RunTokens: { RunTokensPanel: noop }, LoadingState: { LoadingState: noop },
    }, { window: browser().window });
    const view = await render(WorkRunsPage, { projectId: "p1" });
    assert.equal(byTestId(view.root, "work-runs-definitions").length, allowed ? 1 : 0);
    act(() => view.unmount());
  }
});

test("run detail shows its recorded start and says when the trigger is not reported", async () => {
  const { RunOrigin } = load("chat/workflowRun/RunOrigin.tsx");
  const events = [{ id: "e1", kind: "run_started", created_at: "2026-10-03T08:00:00Z", detail: {}, node_id: null, actor_id: "u1" }];
  const known = await render(RunOrigin, { run: {}, events });
  assert.match(JSON.stringify(known.toJSON()), /Started .*3 Oct 2026.*Trigger not reported/);
  const alert = await render(RunOrigin, { run: { test_alert: true }, events });
  assert.match(JSON.stringify(alert.toJSON()), /Trigger: test alert/);
  assert.equal((await render(RunOrigin, { run: {}, events: null })).toJSON(), null, "nothing is guessed before the events load");
});

test("run navigation separates the run list from the run's Work item", async () => {
  const { RunNavigation } = load("chat/workflowRun/RunNavigation.tsx");
  const run = { id: "r1", project_id: "p1", work_item: { id: "wi 1", key: "ABC-1", title: "Login" } };
  const view = await render(RunNavigation, { run, store: null });
  assert.deepEqual(byType(view.root, "a").map((node) => [text(node), node.props.href]), [
    ["‹ Runs", "/chat?area=work&work_view=runs&workspace_id=p1&runs_at=r1"],
    ["Work item ABC-1", "/chat?area=work&work_item_id=wi%201"],
  ]);
});

const session = (id, state, phase, repositories, extra = {}) => ({ id, sourceKey: id.toUpperCase(), title: `Title ${id}`, state, phase,
  tone: "neutral", statusLabel: state, nextAction: "Review the plan", repositories, branches: [], pullRequests: [], agentSessions: [],
  latestAgentSession: null, ...extra });

test("blocked sessions lead; phase and repository narrow the queue", () => {
  const model = load("chat/coding/codingSessionFilters.ts");
  const all = [session("a", "implementing", "implementing", ["web"]), session("b", "blocked", "blocked", ["api"]),
    session("c", "planned", "planning", ["web", "api"])];
  assert.deepEqual(Array.from(model.attentionFirst(all), (item) => item.id), ["b", "a", "c"]);
  const narrowed = (facets) => all.filter((item) => model.matchesFacets(item, facets)).map((item) => item.id);
  assert.deepEqual(narrowed({ phase: "", repository: "api" }), ["b", "c"]);
  assert.deepEqual(narrowed({ phase: "planning", repository: "web" }), ["c"]);
  assert.equal(model.knownFacets({ phase: "planning", repository: "gone" }, all).repository, "", "a filter the list lost does not hide it");
});

test("a session card tells its agent runs apart and names the selected card", async () => {
  const { CodingSessionList } = load("chat/coding/CodingSessionQueue.tsx", { codingQueuePresenter: { sessionCardFacts: () => "facts" } });
  const latest = { id: "t2", status: "active", run_status: "failed", restart: true, started_at: "2026-10-03T08:00:00Z" };
  const repeated = session("a", "blocked", "blocked", ["web"], { agentSessions: [latest, { id: "t1" }], latestAgentSession: latest });
  const view = await render(CodingSessionList, { sessions: [repeated, session("b", "planned", "planning", [])], selectedId: "a", onSelect: noop });
  const cards = byType(view.root, "button");
  assert.match(text(cards[0]), /Latest of 2 agent runs: restarted 3 Oct 2026, .* · failed/);
  assert.doesNotMatch(text(cards[1]), /agent run/);
  assert.deepEqual(cards.map((card) => card.props["aria-current"]), ["true", undefined]);
});

test("a failed session read shows the error with Load again, never the first-run state", async () => {
  let calls = 0;
  const { CodingAreaWorkspace } = load("chat/coding/CodingAreaWorkspace.tsx", {
    codingApi: { loadCodingWorkspaceData: async () => {
      calls += 1;
      if (calls === 1) throw new Error("Sessions unavailable");
      return { items: [], sessionCandidates: [], repositoryProfiles: [] };
    } },
    workCodingApi: {}, codingAgentStart: { startCodingAgent: noop }, CodingSessionDetail: { CodingSessionDetail: box("detail") },
    CodingConfigurePages: { CodingConfigurePages: () => null }, CodingAreaSidebar: { CodingAreaSidebar: () => null },
    CodingSessionStartDialog: { CodingSessionStartDialog: () => null }, LoadingState: { LoadingState: box("loading") },
    usePluginSlots: { usePluginSlots: () => ({ entries: [] }) }, pluginUiApi: { desktopFetch: noop },
    useActiveWorkspace: { useActiveWorkspace: () => ["w1", noop] },
  }, { window: browser("?area=coding").window });
  const view = await render(CodingAreaWorkspace, {});
  assert.match(text(view.root), /Sessions unavailable/);
  assert.doesNotMatch(text(view.root), /No work items to code on yet|Import work items first/);
  await act(async () => buttonNamed(view.root, "Load again").props.onClick());
  await flush();
  assert.equal(calls, 2);
  assert.match(text(view.root), /No work items to code on yet/);
  const intake = byType(view.root, "a").find((node) => text(node) === "Import work items first");
  assert.equal(intake.props.href, "/chat?area=work&work_view=intake");
  act(() => view.unmount());
});

test("the start dialog without Work items stays locked and leads to Intake", async () => {
  const { CodingSessionStartDialog } = load("chat/coding/CodingSessionStartDialog.tsx", {
    codingSessionPlanRequest: { createCodingSessionPlan: noop },
  });
  const view = await render(CodingSessionStartDialog, { open: true, items: [], repositoryProfiles: [], onClose: noop, onCreated: noop });
  assert.equal(buttonNamed(view.root, "Create change plan and start").props.disabled, true);
  assert.equal(byType(view.root, "a").find((node) => text(node) === "Open Intake").props.href, "/chat?area=work&work_view=intake");
  act(() => view.unmount());
});

test("the page styles stack the runs on phones and use theme tokens only", () => {
  const css = fs.readFileSync(new URL("../../src/styles/chat/phase20-runs.css", import.meta.url), "utf8");
  assert.match(css, /@media \(max-width: 760px\)/);
  assert.match(css, /content: attr\(data-label\)/);
  assert.doesNotMatch(css, /#[0-9a-f]{3,8}\b|rgba?\(/i);
});
