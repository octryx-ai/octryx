// A reopened server-runner thread continues on the pool, on the web and the phone; a person's device, also a missing
// one, is kept exactly as recorded.
import assert from "node:assert/strict";
import { test } from "node:test";

import { applyJobEvent, readJob } from "../../src/chat/devices/deviceJobsModel.ts";
import { jobTargetPlace } from "../../src/features/devices/executionTarget.ts";
import { load, noop, render } from "./renderGuardHarness.mjs";

const raw = (fields = {}) => ({ id: "dj_1", device_id: "dev_a", folder: "/work/a", profile: "governed", status: "idle",
  requested_model: "model-a", events: [], approvals: [], ...fields });

async function reopened(job) {
  const set = [];
  const { DeviceJobPanel } = load("chat/devices/DeviceJobPanel.tsx", {
    deviceJobsApi: { loadDeviceJobs: async () => ({ items: [job] }) },
    executionTarget: { hasExecutionTarget: () => false, jobTargetPlace, setExecutionTarget: (...args) => set.push(args) },
  }, { window: { addEventListener: noop, removeEventListener: noop, setInterval: () => 1, clearInterval: noop } });
  await render(DeviceJobPanel, { sessionId: "s1", messages: [] });
  assert.equal(set.length, 1);
  return set[0][1];
}

test("the web chat restores the pool only for a job the platform marked", async () => {
  const pool = await reopened(raw({ pool: true }));
  assert.deepEqual([pool.deviceId, pool.folder, pool.model], ["pool", "", "model-a"]);
  for (const fields of [{ pool: false }, {}, { pool: "true" }, { device_id: "gone", pool: false }]) {
    const own = await reopened(raw(fields));
    assert.deepEqual([own.deviceId, own.folder], [fields.device_id ?? "dev_a", "/work/a"]);
  }
});

test("a live event without the marker keeps the listed one", () => {
  const [job] = applyJobEvent([readJob(raw({ pool: true }))], { job: raw({ status: "running" }), eventType: "stop_requested" });
  assert.deepEqual([job.status, job.pool], ["running", true]);
});

test("the phone replies to the pool or to the recorded device", async () => {
  const bodies = [];
  const { chatPageSubmit } = load("mobile/chatPageSubmit.ts", { mobileApi: { send: async (body) => { bodies.push(body); }, takeOver: noop } });
  for (const pool of [true, false]) {
    await chatPageSubmit({ draft: "Go", job: readJob(raw({ pool })), onServer: false, setError: noop, refresh: async () => {},
      sessionId: `s-${pool}`, projectId: "p1", serverOptions: {}, onModelSent: noop,
      turnOptions: { model: "model-a", modelPick: { deviceId: pool ? "pool" : "dev_a" }, effort: "", permissionMode: "" } })();
  }
  assert.deepEqual(bodies.map(({ execution_target: sent }) => [sent.device_id, sent.folder, sent.model_chosen]),
    [["pool", "", true], ["dev_a", "/work/a", true]]);
});

test("the phone asks for the pool's models without a device id", async () => {
  const asked = [];
  const { TurnOptionsBar } = load("mobile/TurnOptionsBar.tsx", { mobileApi: { loadPolicy: async () => ({}),
    loadDeviceModels: async (_project, _profile, deviceId) => { asked.push(deviceId); return { profile: "governed", models: [] }; } } });
  for (const deviceId of ["pool", "dev_a"]) {
    await render(TurnOptionsBar, { options: { model: "", effort: "", permissionMode: "" }, onChange: noop, projectId: "p1",
      profile: "governed", deviceId });
  }
  assert.deepEqual(asked, ["", "dev_a"]);
});
