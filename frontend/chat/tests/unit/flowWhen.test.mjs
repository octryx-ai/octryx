// Work › Flows › When: the model reads the When types and a flow's When and says them in words; the Start card adds
// and removes a change and saves it through the server, showing a refusal in its words. Requests are stubs.
import assert from "node:assert/strict";
import { test } from "node:test";
import { act, flush, load, render, text } from "./renderGuardHarness.mjs";
import { lastTriggerText, readWhen, readWhenTypes, whenBody, whenText } from "../../src/chat/work/flows/whenModel.ts";

const TYPES = { types: [{ type: "work_item.created", title: "A new Work item", filterable: ["kind", "customer"], sources: [], external: true },
  { type: "test.changed", title: "A test item changed", filterable: ["status"], sources: ["testsys"] }] };

test("a When reads, says itself in words and goes back to the server's shape", () => {
  const types = readWhenTypes(TYPES);
  const [when] = readWhen([{ type: "work_item.created", source: "jsm", filter: { kind: "Service request", text: "" }, quiet_minutes: 10 }]);
  assert.equal(whenText(when, types), "A new Work item in jsm · kind Service request · at most once per 10 quiet minutes");
  assert.deepEqual(whenBody([when]).when[0], { type: "work_item.created", source: "jsm", filter: { kind: "Service request" }, quiet_minutes: 10 });
  assert.equal(lastTriggerText({ state: "refused", reason: "the flow is paused", title: "Printer", type: "", at: "" }),
    "Refused: the flow is paused (Printer)");
  assert.equal(lastTriggerText({ state: "started", reason: "", title: "", type: "", at: "" }), "Started by a change");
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

test("the Start card adds a change with its source and filter, removes one, and shows a refusal", async () => {
  const saved = { flow: { when: [{ type: "test.changed", source: "testsys", filter: { status: "Open" }, quiet_minutes: 0 }] } };
  const { calls, chatApiClient } = stubbedApi({ "GET /api/v1/team-flows/when-types": TYPES, "PUT /api/v1/team-flows/f1/when": saved });
  const { WhenCard } = load("chat/work/flows/WhenCard.tsx", { chatApiClient });
  const view = await render(WhenCard, { flowId: "f1", workspaceId: "w1", when: [], mayChange: true });
  await flush();
  await act(async () => view.root.findByProps({ "aria-label": "Start when" }).props.onChange({ target: { value: "test.changed" } }));
  await act(async () => view.root.findByProps({ "aria-label": "From" }).props.onChange({ target: { value: "testsys" } }));
  await act(async () => view.root.findByProps({ "aria-label": "Status (now)" }).props.onChange({ target: { value: "Open" } }));
  await act(async () => view.root.findByProps({ children: "Add" }).props.onClick());
  await flush();
  const [, , body] = calls.find(([, method]) => method === "PUT");
  assert.deepEqual(JSON.parse(body), { when: [{ type: "test.changed", source: "testsys", filter: { status: "Open" }, quiet_minutes: 0 }] });
  assert.match(text(view.root.findByProps({ "data-testid": "flow-when-item" })), /A test item changed in testsys · status \(now\) Open/);
  act(() => view.unmount());
  const refusing = stubbedApi({ "GET /api/v1/team-flows/when-types": TYPES,
    "PUT /api/v1/team-flows/f1/when": Object.assign(new Error("This change comes from outside the company."), { status: 422 }) });
  const { WhenCard: Refused } = load("chat/work/flows/WhenCard.tsx", { chatApiClient: refusing.chatApiClient });
  const second = await render(Refused, { flowId: "f1", workspaceId: "w1", when: readWhen(saved.flow.when), mayChange: true });
  await flush();
  await act(async () => second.root.findByProps({ children: "Remove" }).props.onClick());
  await flush();
  assert.match(text(second.root.findByProps({ role: "alert" })), /comes from outside the company/);
  act(() => second.unmount());
});

test("a flow paused as a possible loop says so, and its author raises the starts on one item per day", async () => {
  const { pausedText } = load("chat/work/flows/workFlowsModel.ts", {});
  assert.match(pausedText({ pausedReason: "possible_trigger_loop" }), /kept starting on the same item/);
  const { calls, chatApiClient } = stubbedApi({ "GET /api/v1/team-flows/when-types": TYPES, "PATCH /api/v1/team-flows/f1": {} });
  const { WhenCard } = load("chat/work/flows/WhenCard.tsx", { chatApiClient });
  const when = readWhen([{ type: "test.changed", source: "testsys", filter: {}, quiet_minutes: 0 }]);
  const view = await render(WhenCard, { flowId: "f1", workspaceId: "w1", when, mayChange: true, loopThreshold: 3 });
  await flush();
  await act(async () => view.root.findByProps({ "aria-label": "Starts on one item per day" }).props.onChange({ target: { value: "6" } }));
  await act(async () => view.root.findByProps({ children: "Save" }).props.onClick());
  await flush();
  const [, , body] = calls.find(([, method]) => method === "PATCH");
  assert.deepEqual(JSON.parse(body), { loop_threshold: 6 });
  act(() => view.unmount());
});
