// The phone's model pick: kept per chat and device, sent as chosen once, never carried to another chat.
import assert from "node:assert/strict";
import { test } from "node:test";
import { createElement } from "react";

import {
  initialTurnOptions, modelChosenOn, readTurnOptions, turnOptionsToStore, withoutSentPick,
} from "../../src/mobile/mobileTurnOptions.ts";
import { act, load, noop, render } from "./renderGuardHarness.mjs";

const options = (fields = {}) => ({ model: "co-opus", effort: "", permissionMode: "", ...fields });
const picked = (deviceId = "dev_a", fields = {}) => options({ modelPick: { deviceId }, ...fields });

function phoneStorage() {
  const kept = new Map();
  return { kept, window: { localStorage: { getItem: (key) => kept.get(key) ?? null, setItem: (key, value) => kept.set(key, value) } } };
}

test("a pick counts on its own device and survives reopening its chat only", () => {
  assert.equal(modelChosenOn(options(), "dev_a"), false);
  assert.equal(modelChosenOn(picked(), "dev_a"), true);
  assert.equal(modelChosenOn(picked(), "dev_b"), false);
  assert.equal(modelChosenOn(picked("dev_a", { model: "" }), "dev_a"), false);
  assert.equal(modelChosenOn(picked(""), "srv_1"), true, "picked while the turn waited for a runner");
  const kept = new Map(turnOptionsToStore("s1", picked()));
  const getItem = (key) => kept.get(key) ?? null;
  assert.equal(modelChosenOn(initialTurnOptions("s1", getItem), "dev_a"), true);
  for (const other of ["s2", null]) {
    assert.equal(initialTurnOptions(other, getItem).model, "co-opus");
    assert.equal(modelChosenOn(initialTurnOptions(other, getItem), "dev_a"), false);
  }
  assert.equal("modelPick" in readTurnOptions('{"model":"co-opus","modelPick":"dev_a"}'), false);
});

test("only the sent pick is spent", () => {
  assert.deepEqual(withoutSentPick(picked("dev_a", { effort: "high" }), picked()), options({ effort: "high" }));
  const next = picked("dev_a", { model: "co-sonnet" });
  assert.equal(withoutSentPick(next, picked()), next);
  assert.equal(withoutSentPick(picked("dev_b"), picked()).modelPick.deviceId, "dev_b");
});

function chatSend(turnOptions, send) {
  const spent = [];
  const { chatPageSubmit } = load("mobile/chatPageSubmit.ts", { mobileApi: { send, takeOver: noop } });
  const submit = chatPageSubmit({ draft: "Go", setDraft: noop, job: { deviceId: "dev_a", folder: "/f", profile: "seat" },
    onServer: false, busy: false, setBusy: noop, setError: noop, refresh: async () => {}, sessionId: "s1",
    projectId: "p1", serverOptions: {}, turnOptions, onModelSent: (sent) => spent.push(sent) });
  return { spent, submit };
}

test("the phone's reply sends its pick and spends it only once delivered", async () => {
  const bodies = [];
  const sent = chatSend(picked(), async (body) => { bodies.push(body); });
  await sent.submit();
  assert.equal(bodies[0].execution_target.model_chosen, true);
  assert.equal(sent.spent.length, 1);
  const refused = chatSend(picked(), async () => { throw new Error("down"); });
  await refused.submit();
  assert.equal(refused.spent.length, 0);
  await chatSend(options(), async (body) => { bodies.push(body); }).submit();
  assert.equal(bodies[1].execution_target.model_chosen, false);
});

test("a new phone chat sends the pick made for its device", async () => {
  const { startNewChat } = load("mobile/newChatStart.ts", { mobileApi: { send: async (body) => { bodies.push(body); return {}; } } });
  const bodies = [];
  const state = { prompt: "Go", busy: false, setBusy: noop, setError: noop, projectId: "p1", serverOptions: {}, folder: "/f",
    billing: "seat", turnOptions: picked() };
  for (const id of ["dev_a", "dev_b"]) await startNewChat(state, { onServer: false, device: { id }, blocked: "" }, noop);
  assert.deepEqual(bodies.map((body) => body.execution_target.model_chosen), [true, false]);
});

async function mountOptions(threadId, window) {
  const { useTurnOptions } = load("mobile/useTurnOptions.ts", {}, { window });
  const seen = {};
  const view = await render(() => {
    [seen.options, seen.update, seen.spend] = useTurnOptions(threadId);
    return createElement("i");
  }, {});
  return { seen, view };
}

test("spending a pick keeps changes made during the send, on screen and in storage", async () => {
  const { window } = phoneStorage();
  const { seen } = await mountOptions("s1", window);
  await act(async () => seen.update({ model: "co-opus", modelPick: { deviceId: "dev_a" } }));
  const sent = seen.options;
  const spend = seen.spend;
  await act(async () => seen.update({ effort: "high" }));
  await act(async () => spend(sent));
  assert.equal(JSON.stringify(seen.options), JSON.stringify(options({ effort: "high" })));
  const again = await mountOptions("s1", window);
  assert.equal(JSON.stringify(again.seen.options), JSON.stringify(options({ effort: "high" })));
});

test("a send that ends after its chat was reopened leaves a newer pick alone", async () => {
  const { window } = phoneStorage();
  const first = await mountOptions("s1", window);
  await act(async () => first.seen.update({ model: "co-opus", modelPick: { deviceId: "dev_a" } }));
  const sent = first.seen.options;
  await act(async () => first.view.unmount());
  const second = await mountOptions("s1", window);
  await act(async () => second.seen.update({ model: "co-sonnet", modelPick: { deviceId: "dev_a" } }));
  await act(async () => first.seen.spend(sent));
  const third = await mountOptions("s1", window);
  assert.deepEqual([third.seen.options.model, modelChosenOn(third.seen.options, "dev_a")], ["co-sonnet", true]);
});

test("the phone's picker marks a pick for its device and can pick the current model again", async () => {
  const changes = [];
  const { TurnOptionsBar } = load("mobile/TurnOptionsBar.tsx", { mobileApi: { loadPolicy: async () => ({}),
    loadDeviceModels: async () => ({ profile: "seat", models: [{ id: "co-opus", display_name: "Co Opus" }] }) } });
  const props = { onChange: (patch) => changes.push(patch), projectId: "p1", profile: "seat", deviceId: "dev_a" };
  const select = async (value) => (await render(TurnOptionsBar, { ...props, options: value })).root
    .findAll((node) => node.type === "select" && node.props["aria-label"] === "Model")[0];
  const repeated = await select(options());
  assert.notEqual(repeated.props.value, "co-opus");
  await act(async () => repeated.props.onChange({ target: { value: "co-opus" } }));
  assert.equal(JSON.stringify(changes), JSON.stringify([{ model: "co-opus", modelPick: { deviceId: "dev_a" } }]));
  assert.equal((await select(picked())).props.value, "co-opus");
  assert.notEqual((await select(picked("dev_b"))).props.value, "co-opus");
});
