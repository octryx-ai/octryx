// Run: node --import ./tests/unit/register-ts.mjs --test tests/unit/entityGraphRequest.test.mjs
//
// The graph explorer's load: one request per view, a superseded one is aborted, and its own longer time limit.
import assert from "node:assert/strict";
import { test } from "node:test";
import { createElement } from "react";
import { act, flush, load, render } from "./renderGuardHarness.mjs";

const GRAPH = "admin/components/entityGraph";
const payload = (name) => ({ store: "workspace_graph", workspace_id: "ws", state: "ok", nodes: [{ id: name }], edges: [] });

// The real hooks and readJson over a fetch that, like the browser's, rejects when its signal aborts.
async function mountLoad() {
  const requests = [];
  const timers = new Map();
  const fetch = (url, { signal }) => new Promise((resolve, reject) => {
    signal.addEventListener("abort", () => reject(signal.reason));
    requests.push({ url: String(url), signal, reject,
      answer: (body) => resolve({ ok: true, status: 200, json: async () => body }) });
  });
  const { useEntityGraphState, useEntityGraphLoad } = load(`${GRAPH}/useEntityGraphPanelState.ts`,
    { kgCanvasLoader: { preloadGraphCanvas() {} } }, {
      fetch, AbortController, AbortSignal,
      setTimeout: (run, ms) => { const id = Symbol("timer"); timers.set(id, { run, ms }); return id; },
      clearTimeout: (id) => timers.delete(id),
      window: { location: { origin: "https://octryx.test" }, clearTimeout() {} },
    });
  let state;
  let reload;
  const Probe = () => {
    state = useEntityGraphState(undefined, "");
    reload = useEntityGraphLoad(state, "ws", undefined);
    return createElement("i");
  };
  const view = await render(Probe, {});
  return { requests, timers, view, state: () => state, reload: () => reload() };
}

test("a changed filter aborts the running load; the late answer and its abort never reach the view", async () => {
  const hook = await mountLoad();
  await act(async () => hook.state().setLayers(["manual"]));
  assert.equal(hook.requests.length, 2);
  assert.equal(hook.requests[0].signal.aborted, true);
  assert.equal(hook.requests[1].signal.aborted, false);
  assert.match(hook.requests[1].url, /layers=manual/);
  await flush();
  assert.equal(hook.state().error, "");
  assert.equal(hook.state().loading, true, "the superseded load does not end the current one's loading state");
  await act(async () => hook.requests[1].answer(payload("current")));
  await act(async () => hook.requests[0].answer(payload("stale")));
  assert.equal(hook.state().payload.nodes[0].id, "current");
  assert.equal(hook.state().loading, false);
  assert.equal(hook.timers.size, 0);
  await act(async () => hook.view.unmount());
});

test("an equal layer selection and a repeated reload do not ask again while the view loads", async () => {
  const hook = await mountLoad();
  await act(async () => hook.state().setLayers([...hook.state().layers]));
  await act(async () => { void hook.reload(); void hook.reload(); });
  assert.equal(hook.requests.length, 1);
  assert.equal(hook.requests[0].signal.aborted, false);
  await act(async () => hook.requests[0].answer(payload("only")));
  assert.equal(hook.state().payload.nodes[0].id, "only");
  await act(async () => { void hook.reload(); });
  assert.equal(hook.requests.length, 2, "a finished view can be loaded again");
  await act(async () => hook.view.unmount());
});

test("the load gives up after its own limit, says so, and Retry loads the graph", async () => {
  const hook = await mountLoad();
  const [limit] = [...hook.timers.values()];
  assert.equal(limit.ms, 90_000);
  await act(async () => limit.run());
  await flush();
  assert.equal(hook.requests[0].signal.aborted, true);
  assert.equal(hook.state().error, "The graph did not load within 90 seconds. Try again.");
  assert.equal(hook.state().loading, false);
  await act(async () => { void hook.reload(); });
  assert.equal(hook.requests.length, 2);
  assert.equal(hook.state().error, "");
  await act(async () => hook.requests[1].answer(payload("retried")));
  assert.equal(hook.state().payload.nodes[0].id, "retried");
  await act(async () => hook.view.unmount());
});

test("a failed load keeps its own message; leaving the page aborts the load and clears its limit", async () => {
  const hook = await mountLoad();
  await act(async () => hook.requests[0].reject(new Error("Network down")));
  await flush();
  assert.equal(hook.state().error, "Network down");
  await act(async () => { void hook.reload(); });
  await act(async () => hook.view.unmount());
  assert.equal(hook.requests[1].signal.aborted, true);
  assert.equal(hook.timers.size, 0);
});
