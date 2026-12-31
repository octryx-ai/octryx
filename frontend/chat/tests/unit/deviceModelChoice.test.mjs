// A device send says whether the person picked its model: the pick counts once, for its own chat and device.
import assert from "node:assert/strict";
import { test } from "node:test";

import { createSendGuard } from "../../src/chat/chatSendGuard.ts";
import { useMessageSend } from "../../src/chat/useMessageSend.ts";
import { composerTargetOf } from "../../src/features/workflowRun/runtimeTargetModel.ts";
import {
  executionTargetSendFields, pickModel, readExecutionTarget, SERVER_TARGET, setExecutionTarget,
} from "../../src/features/devices/executionTarget.ts";
import { act, load, noop, render } from "./renderGuardHarness.mjs";

const device = (fields = {}) => ({ kind: "device", deviceId: "dev_a", folder: "/f", profile: "seat", model: "co-opus", ...fields });
const flag = (target) => executionTargetSendFields(target).execution_target.model_chosen;
const settled = () => new Promise((resolve) => setImmediate(resolve));

function browser(respond) {
  const posts = [];
  globalThis.window = { location: { search: "" }, localStorage: { getItem: () => null, setItem: noop, removeItem: noop } };
  globalThis.fetch = async (url, init) => {
    posts.push({ url: String(url), body: JSON.parse(init.body) });
    return respond(posts.length);
  };
  return posts;
}
const ok = (id) => ({ ok: true, status: 200, statusText: "OK", json: async () => ({ selectedSession: { id } }) });
const down = () => ({ ok: false, status: 502, statusText: "Bad Gateway", json: async () => ({ detail: "down" }) });

function sender(sessionId, extra = {}) {
  return useMessageSend({
    composerValue: "Run the tests", setComposerValue: noop, draftAttachments: [], setDraftAttachments: noop,
    editingMessage: null, setEditingMessage: noop, selectedSession: sessionId ? { id: sessionId } : null,
    selectedProjectId: "p1", selectedRuntimeTargetId: "", selectedThinkingLevel: "light", selectedAgentId: "",
    selectedWorkflowKey: "", routingOverridesEnabled: false, sending: false, setSending: noop, setPendingPrompt: noop,
    setError: noop, setGenerateTaskResult: noop, composerHistory: [], setComposerHistory: noop,
    setComposerHistoryIndex: noop, composerNavigationDraftRef: { current: "" }, composerDraftKey: "d",
    chatHistoryStorageKey: "h", applyState: noop, sendGuard: createSendGuard(), ...extra,
  });
}

test("only a deliberate pick of a model is sent as chosen", () => {
  assert.equal(flag(device()), false);
  assert.equal(flag(pickModel(device(), "co-opus")), true);
  assert.equal(flag(pickModel(device(), "")), false);
  assert.equal(flag(composerTargetOf({ kind: "device", device_id: "dev_a", folder: "/f", model: "co-opus" })), false);
});

test("a delivered pick is not repeated by the follow-up", async () => {
  const posts = browser(() => ok("s-follow"));
  setExecutionTarget("s-follow", pickModel(device(), "co-opus"));
  await sender("s-follow").handleSend();
  await sender("s-follow").handleSend();
  assert.deepEqual(posts.map(({ body }) => [body.execution_target.model, body.execution_target.model_chosen]),
    [["co-opus", true], ["co-opus", false]]);
});

test("a failed send keeps the pick for its retry", async () => {
  const posts = browser((count) => (count === 1 ? down() : ok("s-retry")));
  setExecutionTarget("s-retry", pickModel(device(), "co-opus"));
  const { handleSend } = sender("s-retry");
  await handleSend();
  await handleSend();
  assert.deepEqual(posts.map(({ body }) => body.execution_target.model_chosen), [true, true]);
});

test("a rerun sends no target, so the pick waits for the next message", async () => {
  const posts = browser(() => ok("s-rerun"));
  setExecutionTarget("s-rerun", pickModel(device(), "co-opus"));
  await sender("s-rerun", { editingMessage: { id: "m1", content: "x" } }).handleSend();
  assert.equal("execution_target" in posts[0].body, false);
  assert.equal(flag(readExecutionTarget("s-rerun")), true);
});

test("a pick made while a message is on its way belongs to the next one", async () => {
  let release;
  browser(() => new Promise((resolve) => { release = () => resolve(ok("s-queue")); }));
  setExecutionTarget("s-queue", pickModel(device(), "co-opus"));
  const sending = sender("s-queue").handleSend();
  await settled();
  setExecutionTarget("s-queue", pickModel(readExecutionTarget("s-queue"), "co-sonnet"));
  release();
  await sending;
  assert.deepEqual([readExecutionTarget("s-queue").model, flag(readExecutionTarget("s-queue"))], ["co-sonnet", true]);
});

test("a new chat hands its thread the model without the pick and leaves other chats alone", async () => {
  const posts = browser(() => ok("s-created"));
  setExecutionTarget("s-other", pickModel(device(), "co-opus"));
  setExecutionTarget(null, pickModel(device(), "co-opus"));
  await sender(null).handleSend();
  assert.equal(posts[0].body.execution_target.model_chosen, true);
  assert.deepEqual([readExecutionTarget("s-created").model, flag(readExecutionTarget("s-created"))], ["co-opus", false]);
  assert.equal(readExecutionTarget(null).kind, SERVER_TARGET.kind);
  assert.equal(flag(readExecutionTarget("s-other")), true);
});

async function modelPill(target, models = ["co-opus", "co-sonnet"]) {
  const set = [];
  const { DeviceModelPill } = load("chat/devices/DeviceModelPill.tsx", {
    devicesApi: { loadDeviceRunModels: async () => ({ profile: "seat", models: models.map((id) => ({ id, display_name: `Name ${id}` })) }) },
    executionTarget: { pickModel, setExecutionTarget: (...args) => set.push(args) },
  });
  const view = await render(DeviceModelPill, { sessionId: "s1", projectId: "p1", target, disabled: false });
  return { set, select: view.root.findByType("select"), options: view.root.findAllByType("option") };
}

test("the current model can be picked again, which a select reports only from another option", async () => {
  const { set, select, options } = await modelPill(device());
  assert.notEqual(select.props.value, "co-opus");
  assert.equal(options.filter((option) => option.props.value === select.props.value).length, 1);
  assert.equal(options.find((option) => option.props.value === select.props.value).children.join(""), "Name co-opus (current)");
  await act(async () => select.props.onChange({ target: { value: "co-opus" } }));
  assert.equal(set[0][0], "s1");
  assert.equal(flag(set[0][1]), true);
});

test("a picked model is the selected row, and one the profile does not offer drops with its pick", async () => {
  const kept = await modelPill(pickModel(device(), "co-opus"));
  assert.equal(kept.select.props.value, "co-opus");
  assert.deepEqual(kept.options.map((option) => option.props.value), ["", "co-opus", "co-sonnet"]);
  const dropped = await modelPill(pickModel(device(), "co-opus"), ["co-sonnet"]);
  assert.deepEqual([dropped.set[0][1].model, flag(dropped.set[0][1])], ["", false]);
});
