// Flow generation on a person's own seat: the admin allows it (Models › Defaults › Task models) and each person
// chooses it per generation with "Use my own seat", shown only while allowed. Requests are stubs.
import assert from "node:assert/strict";
import { test } from "node:test";

import { byTestId, render as renderSettings, server, text as settingsText } from "./settingsRenderHarness.mjs";
import { act, flush, load, render, text } from "./renderGuardHarness.mjs";

const CARD = "admin/components/modelSelection/SeatGenerationCard.tsx";
const RUNTIME_SETTINGS = "/admin/chat/api/panel/runtime-settings";

test("the admin card shows the stored permission and saves only its own field", async () => {
  const state = { allowed: true };
  const srv = server((call) => {
    if (call.method === "PUT") state.allowed = call.body.allow_seat_generation;
    return { status: 200, body: { allow_seat_generation: state.allowed } };
  });
  const view = await renderSettings(CARD, "SeatGenerationCard", srv);
  assert.ok(settingsText(view.root).includes("Let people generate flows on their own seat"));
  assert.ok(settingsText(view.root).includes("no fallback to the company model"));
  assert.equal(byTestId(view, "seat-generation-allowed")[0].props.checked, true);
  await act(async () => byTestId(view, "seat-generation-allowed")[0].props.onChange({ target: { checked: false } }));
  const put = srv.calls.find((call) => call.method === "PUT");
  assert.equal(put.url, RUNTIME_SETTINGS);
  assert.deepEqual(put.body, { allow_seat_generation: false });
  assert.equal(byTestId(view, "seat-generation-allowed")[0].props.checked, false);
  assert.ok(settingsText(view.root).includes("Saved."));
});

function stubbedApi(allowed) {
  const calls = [];
  const answers = { "GET /api/v1/team-flows/blocks": { kinds: [] },
    "GET /api/v1/team-flows/settings": { authors: "members", may_author: true, seat_generation_allowed: allowed },
    "POST /api/v1/team-flows/generate": { valid: true, blocks: [], gaps: [], schedule: null } };
  const readJson = async (path, init) => {
    calls.push([path, init?.method ?? "GET", init?.body ?? null]);
    return answers[`${init?.method ?? "GET"} ${path.split("?")[0]}`] ?? {};
  };
  return { calls, chatApiClient: { readJson } };
}

async function draft(view, calls) {
  await act(async () => view.root.findByProps({ "aria-label": "What should the flow do?" }).props.onChange({ target: { value: "a brief" } }));
  await act(async () => view.root.findByProps({ children: "Draft it from my words" }).props.onClick());
  await flush();
  const sent = calls.filter(([path, method]) => method === "POST" && path === "/api/v1/team-flows/generate");
  return JSON.parse(sent[sent.length - 1][2]);
}

test("the seat toggle is hidden while not allowed and the request names no seat", async () => {
  const { calls, chatApiClient } = stubbedApi(false);
  const { GenerateFlow } = load("chat/work/flows/GenerateFlow.tsx", { chatApiClient });
  const view = await render(GenerateFlow, { workspaceId: "w1", onMade: () => {} });
  await flush();
  const form = view.root.findByProps({ "data-testid": "work-flows-generate" });
  assert.equal(form.findAllByProps({ "data-testid": "work-flows-seat" }).length, 0);
  assert.ok(calls.some(([path]) => path === "/api/v1/team-flows/settings?workspace_id=w1"));
  assert.deepEqual(await draft(view, calls), { workspace_id: "w1", description: "a brief" });
  act(() => view.unmount());
});

test("with the seat allowed, the toggle sends use_seat only while it is on", async () => {
  const { calls, chatApiClient } = stubbedApi(true);
  const { GenerateFlow } = load("chat/work/flows/GenerateFlow.tsx", { chatApiClient });
  const view = await render(GenerateFlow, { workspaceId: "w1", onMade: () => {} });
  await flush();
  const [toggle] = view.root.findByProps({ "data-testid": "work-flows-generate" }).findAllByProps({ "data-testid": "work-flows-seat" });
  assert.match(text(toggle), /Use my own seat/);
  assert.deepEqual(await draft(view, calls), { workspace_id: "w1", description: "a brief" });
  await act(async () => view.root.findByProps({ type: "checkbox" }).props.onChange());
  assert.equal(view.root.findByProps({ type: "checkbox" }).props.checked, true);
  assert.deepEqual(await draft(view, calls), { workspace_id: "w1", description: "a brief", use_seat: true });
  act(() => view.unmount());
});
