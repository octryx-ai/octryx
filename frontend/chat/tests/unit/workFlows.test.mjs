// Work › Flows: the model reads the API, the picker writes a cron line with its own zone and reads it back; the page
// lists flows, makes one from the template and shows a refusal in the server's words. Requests are stubs.
import assert from "node:assert/strict";
import { test } from "node:test";
import { act, flush, load, noop, render, text } from "./renderGuardHarness.mjs";
import {
  costLine, cronFromPicked, pausedText, pickedFromCron, readFlows, readSources, runWord, scheduleText, settingText,
} from "../../src/chat/work/flows/workFlowsModel.ts";

const FLOW = { id: "f1", name: "Team daily", active: true, schedule: { cron: "0 8 * * mon-fri", timezone: "Europe/Zurich" },
  next_run_at: "2026-11-30T08:00:00+01:00", month_cost_usd: 0.25, budget: {}, may_change: true, may_run: true,
  runs: [{ id: "r1", status: "waiting", outcome: null, created_at: "2026-11-29T07:00:00Z", session_id: "s1" }] };

test("the picker writes a cron line with its zone and reads it back; other cron lines stay as written", () => {
  const schedule = cronFromPicked({ days: "weekdays", time: "08:05", timezone: "Europe/Zurich" });
  assert.deepEqual(schedule, { cron: "5 8 * * mon-fri", timezone: "Europe/Zurich" });
  assert.deepEqual(pickedFromCron(schedule), { days: "weekdays", time: "08:05", timezone: "Europe/Zurich" });
  assert.equal(scheduleText(schedule), "Mon–Fri at 08:05 (Europe/Zurich)");
  assert.equal(scheduleText({ cron: "0 9 * * *", timezone: null }), "Every day at 09:00 (server time)");
  assert.equal(pickedFromCron({ cron: "0 8 1 * *", timezone: null }), null);
  assert.equal(scheduleText({ cron: "0 8 1 * *", timezone: null }), 'On the schedule "0 8 1 * *" (server time)');
  assert.equal(scheduleText(null), "Not scheduled: runs only when started");
});

test("flows read their schedule, cost, cap and runs; sources read their keys", () => {
  const [flow] = readFlows({ flows: [FLOW, { name: "no id" }] });
  assert.equal(flow.monthCost, 0.25);
  assert.equal(costLine(flow), "0.25 USD this month");
  assert.equal(costLine({ monthCost: 1, cap: 5 }), "1.00 USD this month of 5.00 USD");
  assert.equal(runWord(flow.runs[0]), "Waiting for you");
  assert.equal(runWord({ status: "completed", outcome: "blocked" }), "Stopped");
  const read = readSources({ may_connect: true, sources: [{ key: "jira", title: "Jira", bound: true, settings: { project_key: "OPS" } }, {}] });
  assert.equal(read.mayConnect, true);
  assert.deepEqual(read.sources, [{ key: "jira", title: "Jira", external: false, bound: true, available: true, settings: { project_key: "OPS" },
    builtIn: false }]);
  assert.equal(readSources({ sources: [{ key: "trigger", bound: true, built_in: true }] }).sources[0].builtIn, true);
  assert.equal(settingText(read.sources[0]), "Jira (OPS)");
});

function stubbedApi(answers) {
  const calls = [];
  const readJson = async (path, init) => {
    calls.push([path, init?.method ?? "GET", init?.body ?? null]);
    const answer = answers[`${init?.method ?? "GET"} ${path.split("?")[0]}`];
    if (answer instanceof Error) throw answer;
    return answer ?? {};
  };
  return { calls, chatApiClient: { readJson } };
}

const STUBS = (chatApiClient) => ({ chatApiClient, TimeText: { TimeText: (p) => p.value } });

test("the page lists the flows and makes a daily brief from the chosen source, schedule and approval", async () => {
  const { calls, chatApiClient } = stubbedApi({ "GET /api/v1/team-flows": { flows: [FLOW] },
    "GET /api/v1/team-flows/sources": { sources: [{ key: "jira", title: "Jira", bound: true, settings: { project_key: "OPS" } },
      { key: "servicenow", title: "ServiceNow", bound: false, external: true }] }, "POST /api/v1/team-flows": { flow: FLOW } });
  const { WorkFlowsPage } = load("chat/work/flows/WorkFlowsPage.tsx", STUBS(chatApiClient));
  const view = await render(WorkFlowsPage, { workspaceId: "w1" });
  assert.match(text(view.root.findByProps({ "data-testid": "work-flows-row" })), /Team daily.*Mon–Fri at 08:00 \(Europe\/Zurich\).*0\.25 USD this month.*Waiting for you/s);
  const form = view.root.findByProps({ "data-testid": "work-flows-new" });
  await act(async () => form.findByProps({ type: "checkbox", checked: false }).props.onChange());
  await act(async () => form.findByProps({ children: "Make the flow" }).props.onClick());
  await flush();
  const made = calls.find(([path, method]) => method === "POST" && path === "/api/v1/team-flows");
  const body = JSON.parse(made[2]);
  assert.equal(body.template, "daily_brief");
  assert.deepEqual(body.params.sources, [{ step: "source_1", title: "Jira", source: "jira" }]);
  assert.equal(form.findAllByProps({ type: "checkbox" }).length, 2, "only the connected source and the approval");
  assert.equal(view.root.findAllByProps({ children: "Connect" }).length, 0, "a member connects nothing");
  assert.equal(body.params.approval, true);
  assert.equal(body.schedule.cron, "0 8 * * mon-fri");
  const after = view.root.findByProps({ "data-testid": "work-flows-new" });
  assert.equal(after.findAllByProps({ type: "checkbox", checked: true }).length, 1, "made: only the approval stays on");
  const link = view.root.findByProps({ "data-testid": "work-flows-run-link" });
  assert.deepEqual([link.props.href, text(link)], ["/chat?session_id=s1", "Open the decision"]);
  act(() => view.unmount());
});

test("without a connected source the page says so instead of offering an empty form; a refusal shows its words", async () => {
  // The built-in source is always connected but reads only what started a run: a scheduled brief has no use for it.
  const builtIn = { key: "trigger", title: "The change that started this flow", bound: true, built_in: true };
  const { chatApiClient } = stubbedApi({ "GET /api/v1/team-flows": { flows: [FLOW] },
    "GET /api/v1/team-flows/sources": { sources: [builtIn] },
    "POST /api/v1/team-flows/f1/run": Object.assign(new Error("No server runner is set up."), { status: 409 }) });
  const { WorkFlowsPage } = load("chat/work/flows/WorkFlowsPage.tsx", STUBS(chatApiClient));
  const view = await render(WorkFlowsPage, { workspaceId: "w1" });
  assert.equal(view.root.findAllByProps({ "data-testid": "work-flows-no-source" }).length, 1);
  await act(async () => view.root.findByProps({ children: "Run now" }).props.onClick());
  await flush();
  assert.equal(text(view.root.findByProps({ role: "alert" })), "No server runner is set up.");
  act(() => view.unmount());
  noop();
});


test("a paused flow says why, and a member who may only view it gets no controls", async () => {
  assert.equal(pausedText({ pausedReason: "author_role_lost" }), "Paused: its author may no longer make flows here");
  assert.equal(pausedText({ pausedReason: null }), "Paused");
  const paused = { ...FLOW, active: false, paused_reason: "author_left", may_change: false, may_run: false };
  const { chatApiClient } = stubbedApi({ "GET /api/v1/team-flows": { flows: [paused] }, "GET /api/v1/team-flows/sources": { sources: [] } });
  const { WorkFlowsPage } = load("chat/work/flows/WorkFlowsPage.tsx", STUBS(chatApiClient));
  const view = await render(WorkFlowsPage, { workspaceId: "w1" });
  assert.equal(text(view.root.findByProps({ "data-testid": "work-flows-state" })), "Paused: its author is no longer in this Workspace");
  for (const label of ["Run now", "Pause", "Resume", "Remove", "Change when"]) {
    assert.equal(view.root.findAllByProps({ children: label }).length, 0, label);
  }
  act(() => view.unmount());
});

test("a Workspace admin connects a source with its one setting and disconnects one", async () => {
  const { calls, chatApiClient } = stubbedApi({ "GET /api/v1/team-flows": { flows: [] },
    "GET /api/v1/team-flows/sources": { may_connect: true, sources: [
      { key: "jira", title: "Jira", bound: true, settings: { project_key: "OPS" } },
      { key: "servicenow", title: "ServiceNow", bound: false, external: true },
      { key: "plugin:acme.desk:tickets", title: "plugin:acme.desk:tickets", bound: true, available: false, external: true }] } });
  const { WorkFlowsPage } = load("chat/work/flows/WorkFlowsPage.tsx", STUBS(chatApiClient));
  const view = await render(WorkFlowsPage, { workspaceId: "w1" });
  const rows = view.root.findAllByProps({ "data-testid": "work-flows-source" });
  assert.match(text(rows[2]), /its plugin is no longer on here/);
  assert.equal(rows[2].findAllByProps({ children: "Disconnect" }).length, 1);
  assert.equal(view.root.findAllByProps({ "data-testid": "work-flows-new" }).length, 1);
  assert.match(text(rows[1]), /ServiceNow.*Not connected · customer content/s);
  await act(async () => rows[1].findByProps({ "aria-label": "ServiceNow table" }).props.onChange({ target: { value: "incident" } }));
  await act(async () => rows[1].findByProps({ children: "Connect" }).props.onClick());
  await act(async () => rows[0].findByProps({ children: "Disconnect" }).props.onClick());
  assert.equal(calls.filter(([, method]) => method === "PUT").length, 1, "disconnect waits for confirmation");
  await act(async () => rows[0].findByProps({ children: "Keep connected" }).props.onClick());
  assert.equal(calls.filter(([, method]) => method === "PUT").length, 1);
  await act(async () => rows[0].findByProps({ children: "Disconnect" }).props.onClick());
  await act(async () => rows[0].findByProps({ "data-testid": "work-flows-disconnect-confirm" }).props.onClick());
  await flush();
  const puts = calls.filter(([, method]) => method === "PUT").map(([path, , body]) => [path, JSON.parse(body)]);
  assert.deepEqual(puts, [
    ["/api/v1/team-flows/sources?workspace_id=w1", { source: "servicenow", bound: true, settings: { table: "incident" } }],
    ["/api/v1/team-flows/sources?workspace_id=w1", { source: "jira", bound: false }]]);
  act(() => view.unmount());
});

test("a person who may not make flows sees them without the form", async () => {
  const { calls, chatApiClient } = stubbedApi({ "GET /api/v1/team-flows": { flows: [FLOW] },
    "GET /api/v1/team-flows/sources": { sources: [{ key: "octryx", title: "Octryx", bound: true }] },
    "GET /api/v1/team-flows/settings": { authors: "members", may_author: false } });
  const { WorkFlowsPage } = load("chat/work/flows/WorkFlowsPage.tsx", STUBS(chatApiClient));
  const view = await render(WorkFlowsPage, { workspaceId: "w1" });
  assert.equal(view.root.findAllByProps({ "data-testid": "work-flows-new" }).length, 0);
  assert.equal(view.root.findAllByProps({ "data-testid": "work-flows-not-author" }).length, 1);
  assert.ok(calls.some(([path]) => path === "/api/v1/team-flows/settings?workspace_id=w1"));
  act(() => view.unmount());
});
