import { assert, test, noop, act, flush, load, render, text, button, ITEM } from "./phase20agentsSupport.mjs";

test("phone: a run does not start on an unknown place, and a refused device shows the reason", async () => {
  let fail = true;
  const started = [];
  const mobileApi = {
    loadStartable: async () => ({ workflows: [{ key: "bug-fix", title: "Bug fix" }] }),
    loadRuntimeTargets: async () => { if (fail) throw new Error("offline"); return { default: "mac", options: [
      { key: "mac", label: "Mac", target: { kind: "device", device_id: "d1", folder: "/repo" } }] }; },
    startRun: async (body) => { started.push(body); throw Object.assign(new Error("no"), { code: "some_refusal" }); },
  };
  const { RunStart } = load("mobile/RunStart.tsx", { mobileApi });
  const view = await render(RunStart, { item: ITEM, issueType: "", onStarted: noop });
  assert.equal(button(view.root, "Start run").props.disabled, true);
  assert.match(text(view.root.findByProps({ role: "alert" })), /Where this run can work could not be loaded/);
  fail = false;
  await act(async () => button(view.root, "Reload").props.onClick());
  await flush();
  await act(async () => button(view.root, "Start run").props.onClick());
  await flush();
  assert.equal(started[0].runtime_target.device_id, "d1");
  assert.match(text(view.root.findByProps({ role: "alert" })), /some refusal/);
  act(() => view.unmount());
});

test("phone: workflows that could not be loaded are not reported as missing", async () => {
  const mobileApi = { loadStartable: async () => { throw new Error("offline"); }, loadRuntimeTargets: async () => ({ options: [] }), startRun: noop };
  const { RunStart } = load("mobile/RunStart.tsx", { mobileApi });
  const view = await render(RunStart, { item: ITEM, issueType: "", onStarted: noop });
  assert.match(text(view.root), /workflows could not be loaded/);
  assert.doesNotMatch(text(view.root), /has no workflow/);
  assert.ok(button(view.root, "Reload"));
  act(() => view.unmount());
});
