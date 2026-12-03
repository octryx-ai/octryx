// Work › Flows posting: the page offers the Workspace's bound channels as the place to post, refuses up front a post
// of customer content without approval, lists the channels with who bound them, and opens one run's brief with the
// items it cites. Requests are stubs.
import assert from "node:assert/strict";
import { test } from "node:test";
import { act, flush, load, render, text } from "./renderGuardHarness.mjs";
import { briefAddress, provenancePath, readBrief, readPostTargets, runWord } from "../../src/chat/work/flows/workFlowsModel.ts";

const FLOW = { id: "f1", name: "Team daily", active: true, schedule: null, month_cost_usd: 0, budget: {}, may_change: true,
  may_run: true, runs: [{ id: "r1", status: "completed", outcome: "done", created_at: "2026-11-30T07:00:00Z" }] };
const TARGET = { id: "t1", name: "daily", classification_ceiling: "internal", own: true, may_remove: true };
const BRIEF = { flow: { id: "f1", name: "Team daily" }, run: { id: "r1", status: "completed", created_at: "2026-11-30T07:00:00Z" },
  brief: { text: "Yesterday: OPS-1 done.", truncated: false },
  items: [{ id: "OPS-1", title: "Checkout copy reviewed", status: "Done", link: "https://jira.example.test/browse/OPS-1", from: "Yesterday" },
    { id: "OPS-2", title: "Unsafe link", link: "javascript:alert(1)" }],
  posted: [{ target: "daily", at: "2026-11-30T07:05:00Z" }] };

function stubbedApi(answers) {
  const calls = [];
  const readJson = async (path, init) => {
    calls.push([path, init?.method ?? "GET", init?.body ?? null]);
    return answers[`${init?.method ?? "GET"} ${path.split("?")[0]}`] ?? {};
  };
  return { calls, chatApiClient: { readJson } };
}

const STUBS = (chatApiClient) => ({ chatApiClient, TimeText: { TimeText: (p) => p.value },
  MarkdownRenderer: { MarkdownRenderer: (p) => p.content } });

test("the model reads channels, a brief and the address that opens it", () => {
  assert.deepEqual(readPostTargets({ targets: [TARGET, { name: "no id" }] }),
    [{ id: "t1", name: "daily", ceiling: "internal", own: true, mayRemove: true }]);
  const brief = readBrief(BRIEF);
  assert.equal(brief.runOutcome, null);
  const stopped = readBrief({ ...BRIEF, run: { ...BRIEF.run, outcome: "blocked" } });
  assert.equal(runWord({ status: stopped.runStatus, outcome: stopped.runOutcome }), "Stopped");
  assert.equal(brief.items[1].link, "");  // only http(s) links are kept
  assert.deepEqual(brief.posted, [{ target: "daily", at: "2026-11-30T07:05:00Z" }]);
  assert.deepEqual(briefAddress("?area=work&work_view=flows&flow_id=f1&run_id=r1"), { flowId: "f1", runId: "r1" });
  assert.equal(briefAddress("?work_view=flows"), null);
});

test("the brief names who let it on and where its provenance is", () => {
  assert.equal(readBrief(BRIEF).approval, null);
  const approved = readBrief({ ...BRIEF, approval: { by: "u1", name: "Dana", at: "2026-12-01T07:02:00Z" } });
  assert.deepEqual(approved.approval, { name: "Dana", at: "2026-12-01T07:02:00Z" });
  assert.equal(provenancePath("f 1", "r1"), "/api/v1/team-flows/f%201/runs/r1/provenance");
});

test("who does what reads its groups and keeps only http(s) links", () => {
  assert.equal(readBrief(BRIEF).team, null);
  assert.equal(readBrief({ ...BRIEF, team: { items: 0, by_assignee: [] } }).team, null);
  const team = readBrief({ ...BRIEF, team: { items: 3,
    by_assignee: [{ label: "Dana", count: 2, items: [{ id: "OPS-1", title: "a", link: "https://jira.example.test/browse/OPS-1" },
      { id: "OPS-2", title: "b", link: "javascript:alert(1)" }] }],
    by_requester: [{ label: "Customer Ltd", count: 1, items: [{ id: "SD-9", title: "c" }] }], by_parent: [] } }).team;
  assert.deepEqual(team.byAssignee[0].items.map((item) => item.link), ["https://jira.example.test/browse/OPS-1", ""]);
  assert.equal(team.byRequester[0].label, "Customer Ltd");
  assert.deepEqual(team.byParent, []);
});

test("a flow posts to the chosen channel; customer content without approval is held back before any request", async () => {
  const { calls, chatApiClient } = stubbedApi({ "GET /api/v1/team-flows": { flows: [] },
    "GET /api/v1/team-flows/sources": { sources: [{ key: "jsm", title: "Service desk", external: true, bound: true }] },
    "GET /api/v1/team-flows/post-targets": { targets: [TARGET] }, "POST /api/v1/team-flows": { flow: FLOW } });
  const { WorkFlowsPage } = load("chat/work/flows/WorkFlowsPage.tsx", STUBS(chatApiClient));
  const view = await render(WorkFlowsPage, { workspaceId: "w1" });
  const form = view.root.findByProps({ "data-testid": "work-flows-new" });
  await act(async () => form.findByProps({ type: "checkbox", checked: false }).props.onChange());
  await act(async () => form.findByProps({ "aria-label": "Post to" }).props.onChange({ target: { value: "t1" } }));
  await act(async () => form.findAllByProps({ type: "checkbox" }).at(-1).props.onChange());  // no approval
  assert.equal(view.root.findAllByProps({ "data-testid": "work-flows-needs-approval" }).length > 0, true);
  assert.equal(form.findByProps({ children: "Make the flow" }).props.disabled, true);
  await act(async () => form.findAllByProps({ type: "checkbox" }).at(-1).props.onChange());
  await act(async () => form.findByProps({ children: "Make the flow" }).props.onClick());
  await flush();
  const made = calls.find(([path, method]) => method === "POST" && path === "/api/v1/team-flows");
  assert.deepEqual(JSON.parse(made[2]).params.post, { target: "t1" });
  assert.match(text(view.root.findByProps({ "data-testid": "work-flows-target" })), /daily.*Yours.*up to internal data/s);
  act(() => view.unmount());
});

test("a run's brief shows its text, the items it cites with their links, and where it was posted", async () => {
  const { chatApiClient } = stubbedApi({ "GET /api/v1/team-flows": { flows: [FLOW] }, "GET /api/v1/team-flows/f1/runs/r1/brief": BRIEF });
  const { WorkFlowsPage } = load("chat/work/flows/WorkFlowsPage.tsx", STUBS(chatApiClient));
  const view = await render(WorkFlowsPage, { workspaceId: "w1" });
  await act(async () => view.root.findByProps({ children: "Open the last brief" }).props.onClick());
  await flush();
  const brief = view.root.findByProps({ "data-testid": "work-flows-brief" });
  assert.match(text(brief), /Team daily.*Posted to daily.*Yesterday: OPS-1 done\..*OPS-1 Checkout copy reviewed/s);
  const [first, second] = brief.findAllByProps({ "data-testid": "work-flows-brief-item" });
  assert.equal(first.findByType("a").props.href, "https://jira.example.test/browse/OPS-1");
  assert.equal(second.findAllByType("a").length, 0);
  await act(async () => brief.findByProps({ children: "All flows" }).props.onClick());
  assert.equal(view.root.findAllByProps({ "data-testid": "work-flows-brief" }).length, 0);
  act(() => view.unmount());
});
