// Run: node --import ./tests/unit/register-ts.mjs --test tests/unit/runModelChoices.test.mjs
import assert from "node:assert/strict";
import { fileURLToPath } from "node:url";
import { test } from "node:test";
import { createElement } from "react";

import { inventory } from "../../scripts/moduleBoundaries.mjs";
import { act, flush, load, noop, render, text } from "./renderGuardHarness.mjs";

const HOOK = "features/workflowRun/useRunModelChoices.ts";
const SHARED = [HOOK, "features/workflowRun/runModelModel.ts", "features/devices/deviceModelRows.ts",
  "features/engines/engineRoutes.ts", "features/engines/modelNames.ts"];
const device = (id, profile = "governed") => ({ kind: "device", device_id: id, folder: "/work", profile });
const answer = (...ids) => ({ profile: "governed", models: ids.map((id) => ({ id, display_name: `Name ${id}` })) });

async function choices(props, loadDeviceRunModels) {
  const { useRunModelChoices } = load(HOOK, { devicesApi: { loadDeviceRunModels } });
  const seen = { changes: [] };
  const Probe = ({ projectId, engine, target, value }) => {
    seen.state = useRunModelChoices(projectId, engine, target, value, (model) => seen.changes.push(model));
    return null;
  };
  const initial = { projectId: "p1", engine: "claude_code", target: device("d1"), value: "", ...props };
  const view = await render(Probe, initial);
  seen.update = async (next) => {
    await act(async () => view.update(createElement(Probe, { ...initial, ...next })));
    await flush();
  };
  seen.values = () => Array.from(seen.state.options, (option) => option.value);
  return seen;
}

test("web and phone share the model choice through features, without reaching into a client", () => {
  const { edges, debt } = inventory(fileURLToPath(new URL("../..", import.meta.url)));
  assert.ok(edges["chat/workflowRun/RunModelSelect.tsx"].includes(HOOK));
  assert.ok(edges["mobile/WorkflowStartCardPhone.tsx"].includes(HOOK));
  const seen = new Set();
  const reach = (file) => edges[file].forEach((next) => {
    if (seen.has(next)) return;
    seen.add(next);
    reach(next);
  });
  SHARED.forEach((file) => {
    assert.ok(edges[file], `${file} is missing`);
    reach(file);
  });
  assert.deepEqual([...seen].filter((file) => /^(admin|chat|mobile)\//.test(file)), []);
  assert.deepEqual(debt.filter((item) => SHARED.some((file) => item.includes(file))), []);
});

test("the device's models follow Automatic; a choice it does not offer is reset", async () => {
  const requests = [];
  const seen = await choices({ value: "gone" }, async (...args) => { requests.push(args); return answer("m1"); });
  assert.deepEqual(requests, [["p1", "governed", "d1"]]);
  assert.deepEqual(seen.values(), ["", "m1"]);
  assert.equal(seen.changes.at(-1), "");
  assert.equal(seen.state.line, "Claude Code · Company model");
  assert.equal(seen.state.hint, null);
});

test("another device loads its own models and a late answer of the former one is dropped", async () => {
  const pending = {};
  const seen = await choices({}, (_project, _profile, id) => new Promise((resolve) => { pending[id] = resolve; }));
  await seen.update({ target: device("d2") });
  await act(async () => pending.d2(answer("second")));
  await act(async () => pending.d1(answer("first")));
  assert.deepEqual(seen.values(), ["", "second"]);
});

test("a failed list, no device and Codex on the own subscription keep their explicit states", async () => {
  const failed = await choices({}, async () => { throw { status: 404 }; });
  assert.deepEqual(failed.values(), [""]);
  assert.match(failed.state.hint, /not yours or no longer exists/);

  const unexpected = async () => assert.fail("no list is loaded");
  const server = await choices({ target: { kind: "server" } }, unexpected);
  assert.equal(server.state.disabled, true);
  assert.equal(server.state.line, null);
  assert.match(server.state.hint, /Pick one of your devices/);

  const codex = await choices({ engine: "codex", target: device("d1", "seat") }, unexpected);
  assert.equal(codex.state.disabled, false);
  assert.ok(codex.values().length > 1);
  assert.equal(codex.state.line, "Codex · Own subscription");
});

test("the web select keeps its label, route line and alert", async () => {
  const picked = [];
  const { RunModelSelect } = load("chat/workflowRun/RunModelSelect.tsx", { useRunModelChoices: {
    useRunModelChoices: () => ({ options: [{ value: "", label: "Automatic" }, { value: "m1", label: "Model one" }],
      disabled: false, line: "Codex · Own subscription", hint: "list hint" }),
  } });
  const props = { id: "model", projectId: "p1", engine: "codex", target: null, value: "", onChange: (model) => picked.push(model) };
  const { root } = await render(RunModelSelect, { ...props, error: "Not allowed" });
  const select = root.findByType("select");
  assert.equal(root.findByType("label").props.htmlFor, select.props.id);
  assert.equal(select.props["aria-invalid"], true);
  assert.equal(text(root.findByProps({ role: "alert" })), "Not allowed");
  assert.equal(text(root.findByProps({ "data-testid": "work-run-model-route" })), "Codex · Own subscription");
  select.props.onChange({ target: { value: "m1" } });
  assert.deepEqual(picked, ["m1"]);
  const plain = await render(RunModelSelect, { ...props, onChange: noop });
  assert.equal(plain.root.findAllByProps({ role: "alert" }).length, 0);
  assert.match(text(plain.root), /list hint/);
});
