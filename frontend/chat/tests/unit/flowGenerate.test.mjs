// Work › Flows › A new flow: the page sends the description, shows the drafted line and the named gaps (or starts an
// empty line), lets the person change the line and makes the flow only when they say so. Requests are stubs.
import assert from "node:assert/strict";
import { test } from "node:test";
import { act, flush, load, render, text } from "./renderGuardHarness.mjs";
import { gapText, readGenerated } from "../../src/chat/work/flows/flowEditorModel.ts";
import { payloadView } from "../../src/features/workflowRun/workflowRunPayloadView.ts";

const KINDS = { kinds: [
  { kind: "gather", title: "Read from a source", max_count: 8, produces: ["gathered_items"], consumes: [],
    fields: [{ name: "source", label: "Source", kind: "choice" }] },
  { kind: "compose", title: "Write a brief", max_count: 1, consumes: ["gathered_items"], produces: ["composed_brief"],
    fields: [{ name: "instruction", label: "What to write", kind: "text" }] },
] };
const DRAFTED = { valid: true, attempts: 1, problem: null, schedule: { cron: "0 8 * * mon-fri", timezone: null },
  blocks: [{ id: "gather_1", kind: "gather", source: "jira" }, { id: "compose_1", kind: "compose", instruction: "Brief." }],
  gaps: [{ need: "new customer requests", missing: "a connected service desk source" }] };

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

test("the model reads a drafted line, its gaps and schedule", () => {
  const read = readGenerated(DRAFTED);
  assert.deepEqual(read.blocks.map((block) => block.kind), ["gather", "compose"]);
  assert.equal(gapText(read.gaps[0]), "new customer requests: needs a connected service desk source");
  assert.deepEqual(read.schedule, { cron: "0 8 * * mon-fri", timezone: null });
  assert.equal(readGenerated({ valid: false, problem: "x" }).blocks.length, 0);
});

test("a description becomes a drafted line with its gaps, and the flow is made only on the person's word", async () => {
  const { calls, chatApiClient } = stubbedApi({ "GET /api/v1/team-flows/blocks": KINDS,
    "POST /api/v1/team-flows/generate": DRAFTED, "POST /api/v1/team-flows": { flow: { id: "f1" } } });
  const { GenerateFlow } = load("chat/work/flows/GenerateFlow.tsx", { chatApiClient });
  let made = 0;
  const view = await render(GenerateFlow, { workspaceId: "w1", onMade: () => { made += 1; } });
  await act(async () => view.root.findByProps({ "aria-label": "What should the flow do?" }).props.onChange({ target: { value: "every morning: what happened" } }));
  await act(async () => view.root.findByProps({ children: "Draft it from my words" }).props.onClick());
  await flush();
  const [, , sent] = calls.find(([path, method]) => method === "POST" && path === "/api/v1/team-flows/generate");
  assert.deepEqual(JSON.parse(sent), { workspace_id: "w1", description: "every morning: what happened" });
  assert.match(text(view.root.findByProps({ "data-testid": "work-flows-gaps" })), /needs a connected service desk source/);
  assert.match(text(view.root.findByProps({ "data-testid": "work-flows-generated" })), /Mon–Fri at 08:00.*Start.*Read from a source.*Write a brief.*Done/s);
  assert.equal(calls.filter(([path, method]) => method === "POST" && path === "/api/v1/team-flows").length, 0);
  await act(async () => view.root.findByProps({ children: "Make the flow" }).props.onClick());
  await flush();
  const [, , body] = calls.find(([path, method]) => method === "POST" && path === "/api/v1/team-flows");
  assert.deepEqual(JSON.parse(body).blocks.map((block) => block.kind), ["gather", "compose"]);
  assert.equal(JSON.parse(body).schedule.cron, "0 8 * * mon-fri");
  assert.equal(made, 1);
  act(() => view.unmount());
});

test("a proposed start on a change is shown, and set only when the person ticks it before making the flow", async () => {
  const proposed = { ...DRAFTED, when: [{ type: "work_item.created", source: "jsm", filter: { text: "P1" }, quiet_minutes: 0 }] };
  const { calls, chatApiClient } = stubbedApi({ "GET /api/v1/team-flows/blocks": KINDS,
    "GET /api/v1/team-flows/when-types": { types: [{ type: "work_item.created", title: "A new Work item", filterable: ["text"] }] },
    "POST /api/v1/team-flows/generate": proposed, "POST /api/v1/team-flows": { flow: { id: "f1" } } });
  const { GenerateFlow } = load("chat/work/flows/GenerateFlow.tsx", { chatApiClient });
  const view = await render(GenerateFlow, { workspaceId: "w1", onMade: () => {} });
  const draft = async () => {
    await act(async () => view.root.findByProps({ "aria-label": "What should the flow do?" }).props.onChange({ target: { value: "when a P1 comes in" } }));
    await act(async () => view.root.findByProps({ children: "Draft it from my words" }).props.onClick());
    await flush();
  };
  const puts = () => calls.filter(([path, method]) => method === "PUT" && path === "/api/v1/team-flows/f1/when");
  await draft();
  const offer = view.root.findByProps({ "data-testid": "work-flows-proposed-when" });
  assert.match(text(offer), /A new Work item in jsm · title contains P1/);
  assert.equal(offer.findByType("input").props.checked, false);
  await act(async () => view.root.findByProps({ children: "Make the flow" }).props.onClick());
  await flush();
  assert.equal(puts().length, 0);
  await draft();
  await act(async () => view.root.findByProps({ "data-testid": "work-flows-proposed-when" }).findByType("input").props.onChange({ target: { checked: true } }));
  await act(async () => view.root.findByProps({ children: "Make the flow" }).props.onClick());
  await flush();
  assert.deepEqual(JSON.parse(puts()[0][2]), { when: [{ type: "work_item.created", source: "jsm", filter: { text: "P1" }, quiet_minutes: 0 }] });
  act(() => view.unmount());
});

test("a line the server could not settle says so and offers nothing to make", async () => {
  const { chatApiClient } = stubbedApi({ "GET /api/v1/team-flows/blocks": KINDS,
    "POST /api/v1/team-flows/generate": { valid: false, problem: "Not a connected source here: salesforce.", blocks: [], gaps: [] } });
  const { GenerateFlow } = load("chat/work/flows/GenerateFlow.tsx", { chatApiClient });
  const view = await render(GenerateFlow, { workspaceId: "w1", onMade: () => {} });
  await act(async () => view.root.findByProps({ "aria-label": "What should the flow do?" }).props.onChange({ target: { value: "Salesforce weekly" } }));
  await act(async () => view.root.findByProps({ children: "Draft it from my words" }).props.onClick());
  await flush();
  assert.match(text(view.root.findByProps({ "data-testid": "work-flows-generate" })), /No line came out that Octryx can run: Not a connected source here: salesforce/);
  assert.equal(view.root.findAllByProps({ children: "Make the flow" }).length, 0);
  act(() => view.unmount());
});

test("an empty line is built block by block, made, and the form starts over", async () => {
  const { calls, chatApiClient } = stubbedApi({ "GET /api/v1/team-flows/blocks": KINDS,
    "POST /api/v1/team-flows": { flow: { id: "f1" } } });
  const { GenerateFlow } = load("chat/work/flows/GenerateFlow.tsx", { chatApiClient });
  const view = await render(GenerateFlow, { workspaceId: "w1", onMade: () => {} });
  await act(async () => view.root.findByProps({ "data-testid": "work-flows-start-empty" }).props.onClick());
  assert.match(text(view.root.findByProps({ "data-testid": "work-flows-generated" })), /Not scheduled.*Start.*Done/s);
  assert.equal(view.root.findByProps({ children: "Make the flow" }).props.disabled, true, "nothing to make yet");
  await act(async () => view.root.findByProps({ "aria-label": "Add a block" }).props.onChange({ target: { value: "gather" } }));
  await act(async () => view.root.findByProps({ children: "Add" }).props.onClick());
  await act(async () => view.root.findByProps({ children: "Make the flow" }).props.onClick());
  await flush();
  const [, , body] = calls.find(([path, method]) => method === "POST" && path === "/api/v1/team-flows");
  assert.deepEqual([JSON.parse(body).name, JSON.parse(body).blocks.map((block) => block.kind)], ["New flow", ["gather"]]);
  assert.equal(view.root.findAllByProps({ "data-testid": "work-flows-generated" }).length, 0);
  act(() => view.unmount());
});

test("a flow's brief on the decision card is Markdown, never one raw line", () => {
  const view = payloadView({ kind: "awaiting_confirmation", subject: "advance", payload: {
    subject: "advance", shows: "composed_brief", posts: true,
    output: { brief: "## Yesterday\n- OPS-1 done", cited: ["OPS-1"], truncated: true } } });
  assert.deepEqual([view.heading, view.markdown, view.text], ["The brief", "## Yesterday\n- OPS-1 done", null]);
  assert.deepEqual(view.lines, ["Written from part of what was gathered: there was more than fits."]);
});
