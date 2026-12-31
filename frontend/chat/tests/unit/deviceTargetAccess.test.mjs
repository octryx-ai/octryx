// A thread's saved device that is gone or not the caller's: no invalid model request, a visible way to switch, and the
// target never changes on its own.
import assert from "node:assert/strict";
import { test } from "node:test";
import { createElement } from "react";

import { POOL_DEVICE_ID, pickModel, runOnLabel, runsOnOwnDevice } from "../../src/features/devices/executionTarget.ts";
import { act, flush, load, render, text } from "./renderGuardHarness.mjs";

const listed = { id: "d1", name: "Device one", os: "linux", connected: true, profiles: ["governed"], folders: ["/src"] };
const saved = (deviceId) => ({ kind: "device", deviceId, folder: "/src", profile: "governed", model: "model-a" });
const rows = { profile: "governed", models: [{ id: "model-a", display_name: "Model A" }] };
const notOwner = () => { throw Object.assign(new Error("refused"), { status: 404, code: "device_target_not_owner" }); };

async function runOn(target, { devices = async () => ({ items: [listed] }), models = async () => rows } = {}) {
  const asked = [];
  const picked = [];
  let current = target;
  const { RunOnControls } = load("chat/devices/RunOnControls.tsx", {
    devicesApi: {
      loadMyDevices: devices,
      loadDeviceRunsPolicy: async () => ({ project_id: "p1", enabled: true, allowed_profiles: ["governed"] }),
      loadDeviceRunModels: async (_project, _profile, deviceId) => { asked.push(deviceId); return models(); },
    },
    executionTarget: {
      POOL_DEVICE_ID, SERVER_TARGET: { kind: "server" }, pickModel, runOnLabel, runsOnOwnDevice,
      setExecutionTarget: (...args) => picked.push(args), useExecutionTarget: () => current,
    },
  });
  const props = { sessionId: "s1", projectId: "p1", workspaceName: "WS", composerDisabled: false };
  const view = await render(RunOnControls, props);
  await flush();
  const root = view.root;
  const select = (label) => root.findAll((node) => node.type === "select" && node.props["aria-label"] === label)[0];
  return {
    asked, picked, root,
    switchTo: async (next) => {
      current = next;
      await act(async () => view.update(createElement(RunOnControls, { ...props })));
      await flush();
    },
    openList: async () => {
      const pill = root.findAll((node) => node.type === "button" && node.props["aria-haspopup"] === "listbox")[0];
      await act(async () => pill.props.onClick());
      await flush();
    },
    pickProfile: (value) => act(async () => select("Profile").props.onChange({ target: { value } })),
    notice: () => root.findAll((node) => node.type === "div" && node.props["data-testid"] === "device-target-unavailable"),
    model: () => select("Model"),
    options: () => root.findAll((node) => node.type === "button" && node.props.role === "option"),
  };
}

// Device reads that the test answers itself, in any order.
function pendingReads() {
  const reads = [];
  const settle = async (answer) => { await act(async () => answer()); await flush(); };
  return {
    devices: () => new Promise((resolve, reject) => reads.push({ resolve, reject })),
    count: () => reads.length,
    answer: (index, items) => settle(() => reads[index].resolve({ items })),
    fail: (index) => settle(() => reads[index].reject(new Error("down"))),
  };
}

test("a listed device asks for its own models and shows no notice", async () => {
  const view = await runOn(saved("d1"));
  assert.deepEqual(view.asked, ["d1"]);
  assert.equal(view.notice().length, 0);
  assert.equal(view.model().props.disabled, false);
});

test("a saved device missing from the list is not asked for models and is switched only by the person", async () => {
  const view = await runOn(saved("gone"));
  assert.deepEqual(view.asked, []);
  assert.equal(view.notice().length, 1);
  assert.equal(view.model().props.disabled, true);
  assert.deepEqual(view.picked, []);

  await act(async () => view.notice()[0].findByType("button").props.onClick());
  await flush();
  assert.deepEqual(view.picked, []);
  const option = view.options().find((item) => text(item).startsWith("Device one"));
  await act(async () => option.props.onClick());
  assert.equal(view.picked.length, 1);
  assert.equal(view.picked[0][1].deviceId, "d1");
});

test("the server pool asks for models without a device id and keeps the run's own model", async () => {
  const view = await runOn({ ...saved(POOL_DEVICE_ID), folder: "", model: "model-of-the-run" });
  assert.deepEqual(view.asked, [""]);
  assert.equal(view.notice().length, 0);
  assert.deepEqual(view.picked, []);
});

test("no models are asked for while the device list is still loading", async () => {
  const view = await runOn(saved("d1"), { devices: () => new Promise(() => {}) });
  assert.deepEqual(view.asked, []);
  assert.equal(view.notice().length, 0);
});

test("an unreadable device list does not call the device removed; the platform's refusal does", async () => {
  const devices = async () => { throw new Error("down"); };
  const served = await runOn(saved("d1"), { devices });
  assert.deepEqual(served.asked, ["d1"]);
  assert.equal(served.notice().length, 0);

  const refused = await runOn(saved("d1"), { devices, models: notOwner });
  assert.equal(refused.notice().length, 1);
  assert.deepEqual(refused.picked, []);
});

test("a listed device refused since the last read shows the notice; another failure does not", async () => {
  const refused = await runOn(saved("d1"), { models: notOwner });
  assert.equal(refused.notice().length, 1);
  assert.deepEqual(refused.picked, []);

  const down = await runOn(saved("d1"), { models: () => { throw new Error("down"); } });
  assert.equal(down.notice().length, 0);
});

test("switching the profile of a pool target clears the model the new profile may refuse", async () => {
  const view = await runOn({ ...saved(POOL_DEVICE_ID), folder: "", profile: "seat", model: "seat-model", modelChosen: true });
  await view.pickProfile("governed");
  assert.equal(view.picked.length, 1);
  const next = view.picked[0][1];
  assert.equal(next.deviceId, POOL_DEVICE_ID);
  assert.equal(next.profile, "governed");
  assert.equal(next.model, "");
  assert.equal(next.modelChosen, false);
});

test("switching the profile of an own device leaves its model to the check against the new rows", async () => {
  const view = await runOn({ ...saved("d1"), profile: "seat" });
  await view.pickProfile("governed");
  assert.equal(view.picked.length, 1);
  assert.equal(view.picked[0][1].profile, "governed");
  assert.equal(view.picked[0][1].model, "model-a");
});

const second = { ...listed, id: "d2", name: "Device two" };

for (const [name, answerOlder] of [
  ["list", (reads) => reads.answer(0, [listed])],
  ["failure", (reads) => reads.fail(0)],
]) {
  test(`a slow older ${name} does not replace the newer device list`, async () => {
    const reads = pendingReads();
    const view = await runOn(saved("d2"), { devices: reads.devices });
    await view.openList();
    assert.equal(reads.count(), 2);
    await reads.answer(1, [listed, second]);
    await answerOlder(reads);
    assert.equal(view.notice().length, 0);
    assert.ok(view.options().some((item) => text(item).startsWith("Device two")));
  });
}

test("a device connected since the last read is checked, not called missing, until its own read answers", async () => {
  const reads = pendingReads();
  const view = await runOn(saved("d1"), { devices: reads.devices });
  await reads.answer(0, [listed]);

  await view.switchTo(saved("d2"));
  assert.equal(reads.count(), 2);
  assert.equal(view.notice().length, 0);
  assert.equal(view.model().props.disabled, false);
  assert.deepEqual(view.asked, ["d1"]);
  await reads.answer(1, [listed, second]);
  assert.equal(view.notice().length, 0);
  assert.deepEqual(view.asked, ["d1", "d2"]);

  await view.switchTo(saved("gone"));
  assert.equal(view.notice().length, 0);
  await reads.answer(2, [listed, second]);
  assert.equal(view.notice().length, 1);
});
