// Run: node --import ./tests/unit/register-ts.mjs --test tests/unit/knowledgeModuleExtraction.test.mjs
import assert from "node:assert/strict";
import { test } from "node:test";
import { createElement } from "react";

import { act, flush, load, render } from "./renderGuardHarness.mjs";

const plain = (value) => JSON.parse(JSON.stringify(value));
const GRAPH = "admin/components/entityGraph";
const KNOWLEDGE = "admin/components/workspaceKnowledge";

test("the canvas code is fetched on the first preload only and shared afterwards", async () => {
  let fetches = 0;
  const Canvas = () => null;
  const stubs = { get KnowledgeGraphCanvas() { fetches += 1; return { __esModule: true, default: Canvas }; } };
  const { preloadGraphCanvas } = load(`${GRAPH}/kgCanvasLoader.ts`, stubs);
  assert.equal(fetches, 0);
  const first = preloadGraphCanvas();
  assert.equal(preloadGraphCanvas(), first);
  assert.equal((await first).default, Canvas);
  const afterFirst = fetches;
  await preloadGraphCanvas();
  assert.equal(fetches, afterFirst);
});

test("the graph's state preloads the canvas without loading the stage", async () => {
  let preloads = 0;
  const stubs = {
    kgCanvasLoader: { preloadGraphCanvas: () => { preloads += 1; } },
    get EntityGraphCanvas() { throw new Error("The state hooks must not load the stage."); },
  };
  const window = { ResizeObserver: class {}, setTimeout, clearTimeout };
  const { useEntityGraphState } = load(`${GRAPH}/useEntityGraphPanelState.ts`, stubs, { window });
  const Probe = () => { useEntityGraphState(undefined, ""); return createElement("i"); };
  const view = await render(Probe, {});
  await act(async () => view.update(createElement(Probe)));
  assert.equal(preloads, 1);
});

test("the source map starts on the first page of every family", () => {
  const { FIRST_SOURCE_PAGE } = load(`${GRAPH}/sourceMapRequest.ts`);
  assert.deepEqual(plain(FIRST_SOURCE_PAGE), { family: "", title: "", page: 1 });
});

class ConnectorRequestError extends Error {
  constructor(status) { super("refused"); this.status = status; }
}

async function gitCandidates(answer, props) {
  const timers = new Map();
  const calls = [];
  let state;
  const { useGitCandidates } = load(`${KNOWLEDGE}/useGitCandidates.ts`, {
    connectionRepositoriesApi: { connectionRepositoriesApi: { gitCandidates: (...args) => { calls.push(args); return answer(...args); } } },
    connectorReasons: { ConnectorRequestError },
  }, {
    setTimeout: (run) => { const id = Symbol("timer"); timers.set(id, run); return id; },
    clearTimeout: (id) => timers.delete(id),
  });
  const Probe = ({ workspaceId, url, wanted, initial }) => {
    state = useGitCandidates(workspaceId, url, wanted, initial);
    return null;
  };
  const view = await render(Probe, props);
  return {
    calls, timers, state: () => plain(state),
    update: (next) => act(async () => view.update(createElement(Probe, next))),
    fire: async () => {
      const due = [...timers.values()];
      timers.clear();
      await act(async () => due.forEach((run) => run()));
      await flush();
    },
  };
}

const URL_A = "https://git.example.test/team/a";
const URL_B = "https://git.example.test/team/b";
const connection = (id) => ({ id, name: id, type: "github" });

test("Git candidates are asked once per settled address and a late answer is dropped", async () => {
  const pending = [];
  const hook = await gitCandidates(() => new Promise((resolve) => pending.push(resolve)),
    { workspaceId: "w", url: URL_A, wanted: true, initial: [connection("listed")] });
  assert.deepEqual(hook.state().candidates, [connection("listed")]);
  assert.equal(hook.calls.length, 0);
  await hook.fire();
  await hook.update({ workspaceId: "w", url: URL_B, wanted: true });
  assert.equal(hook.timers.size, 1);
  await hook.fire();
  assert.deepEqual(hook.calls, [["w", URL_A], ["w", URL_B]]);
  await act(async () => pending[1]({ candidates: [connection("b")] }));
  await act(async () => pending[0]({ candidates: [connection("a")] }));
  assert.deepEqual(hook.state(), { candidates: [connection("b")], urlRefused: null });
});

test("only a 400 is said at the address; other failures leave no candidates", async () => {
  for (const [status, refused] of [[400, true], [403, false]]) {
    const hook = await gitCandidates(() => Promise.reject(new ConnectorRequestError(status)),
      { workspaceId: "w", url: URL_A, wanted: true });
    await hook.fire();
    assert.deepEqual(hook.state().candidates, []);
    assert.equal(Boolean(hook.state().urlRefused), refused);
  }
});

test("an incomplete address or an unwanted lookup asks nothing", async () => {
  for (const props of [{ url: "https://git", wanted: true }, { url: URL_A, wanted: false }]) {
    const hook = await gitCandidates(() => Promise.resolve({ candidates: [] }), { workspaceId: "w", ...props });
    assert.equal(hook.timers.size, 0);
    assert.equal(hook.calls.length, 0);
  }
});
