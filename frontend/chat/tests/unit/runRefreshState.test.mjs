// Refreshing a run: the open findings keep their state while the events load, grow or fail, a kept value is always
// marked as failed to refresh, and an old poll never overwrites a newer run on the phone.
import assert from "node:assert/strict";
import { test } from "node:test";
import { createElement, useEffect, useState } from "react";
import { act, load, noop, render, text } from "./renderGuardHarness.mjs";

const byTestId = (root, id) => root.findAll((node) => typeof node.type === "string" && node.props?.["data-testid"] === id);

function deferred() {
  let resolve;
  let reject;
  const promise = new Promise((yes, no) => { resolve = yes; reject = no; });
  return { promise, resolve, reject };
}
const failure = (status) => Object.assign(new Error("failed"), { status });

function historyFixture() {
  const life = { mounts: 0, unmounts: 0 };
  function OpenFindings({ workspaceId }) {
    const [query, setQuery] = useState("");
    useEffect(() => { life.mounts += 1; return () => { life.unmounts += 1; }; }, []);
    return createElement("input", {
      "data-testid": "findings", "data-workspace": workspaceId, value: query, onChange: (event) => setQuery(event.target.value),
    });
  }
  const { RunHistory } = load("chat/workflowRun/RunHistory.tsx", {
    OpenFindings: { OpenFindings }, StatusLabel: { StatusLabel: () => null }, RemedyAction: { RemedyAction: () => null },
  });
  return { RunHistory, life };
}
const line = (id, findings = false) => ({ id, time: "", title: id, text: "started", auto: null, findings });

test("the open findings keep their search text while events arrive, grow and fail", async () => {
  const { RunHistory, life } = historyFixture();
  const props = { openFindings: [{ id: "f1" }], workspaceId: "w1" };
  const view = await render(RunHistory, { ...props, entries: [] });
  const field = () => byTestId(view.root, "findings")[0];
  await act(async () => field().props.onChange({ target: { value: "login" } }));
  const steps = [
    { entries: [line("a"), line("b", true)] },
    { entries: [line("a"), line("b", true), line("c"), line("d", true)] },
    { entries: [line("a"), line("b", true)], eventsFailed: true },
    { entries: [], eventsFailed: true },
    { entries: [line("a")] },
  ];
  for (const step of steps) {
    await act(async () => view.update(createElement(RunHistory, { ...props, ...step })));
    assert.equal(field().props.value, "login");
    assert.equal(field().props["data-workspace"], "w1");
    assert.equal(view.root.findAllByType("ol")[0].findAll((node) => node.props["data-testid"] === "findings").length, 0);
  }
  assert.deepEqual(life, { mounts: 1, unmounts: 0 });
});

test("a failed history load is said, with and without older lines", async () => {
  const { RunHistory } = historyFixture();
  const view = await render(RunHistory, { entries: [], eventsFailed: true });
  const notice = () => byTestId(view.root, "workflow-run-history-failed").map(text);
  assert.deepEqual(notice(), ["The history could not be loaded."]);
  await act(async () => view.update(createElement(RunHistory, { entries: [line("a")], eventsFailed: true })));
  assert.deepEqual(notice(), ["The history could not be refreshed. These lines may be out of date."]);
  await act(async () => view.update(createElement(RunHistory, { entries: [line("a")] })));
  assert.deepEqual(notice(), []);
  await act(async () => view.update(createElement(RunHistory, { entries: [] })));
  assert.equal(view.toJSON(), null);
});

async function resourceFixture() {
  const reads = [];
  const { useRunResource, useRunResourceState } = load("chat/workflowRun/useRunResource.ts", {
    chatApiClient: { readJson: (path) => { const read = { path, ...deferred() }; reads.push(read); return read.promise; } },
  });
  const seen = {};
  function Probe({ path, refreshKey }) {
    seen.state = useRunResourceState(path, refreshKey);
    return null;
  }
  function PlainProbe({ path, refreshKey }) {
    seen.plain = useRunResource(path, refreshKey);
    return null;
  }
  const mount = async (component, props) => {
    const view = await render(component, props);
    return (next) => act(async () => view.update(createElement(component, next)));
  };
  const state = () => ({ value: seen.state.value, failed: seen.state.failed });
  return { reads, seen, state, mount, Probe, PlainProbe };
}

test("a failed refresh keeps the last good value and marks it until a read succeeds", async () => {
  const { reads, state, mount, Probe } = await resourceFixture();
  const update = await mount(Probe, { path: "/a", refreshKey: 1 });
  assert.deepEqual(state(), { value: null, failed: false });
  await act(async () => reads[0].resolve("one"));
  assert.deepEqual(state(), { value: "one", failed: false });
  await update({ path: "/a", refreshKey: 2 });
  await act(async () => reads[1].reject(failure(503)));
  assert.deepEqual(state(), { value: "one", failed: true });
  await update({ path: "/a", refreshKey: 3 });
  assert.deepEqual(state(), { value: "one", failed: true });
  await act(async () => reads[2].resolve("three"));
  assert.deepEqual(state(), { value: "three", failed: false });
});

test("a value never crosses to another path, and a refused read drops it", async () => {
  const { reads, state, mount, Probe } = await resourceFixture();
  const update = await mount(Probe, { path: "/a", refreshKey: 1 });
  await act(async () => reads[0].resolve("a"));
  await update({ path: "/a", refreshKey: 2 });
  await update({ path: "/b", refreshKey: 2 });
  assert.deepEqual(state(), { value: null, failed: false });
  await act(async () => reads[1].resolve("late a"));
  assert.deepEqual(state(), { value: null, failed: false });
  await act(async () => reads[2].reject(failure(500)));
  assert.deepEqual(state(), { value: null, failed: true });
  await update({ path: "/b", refreshKey: 3 });
  await act(async () => reads[3].resolve("b"));
  for (const [index, status] of [401, 403, 404].entries()) {
    await update({ path: "/b", refreshKey: `refused-${index}` });
    await act(async () => reads.at(-1).reject(failure(status)));
    assert.deepEqual(state(), { value: null, failed: true });
    await update({ path: "/b", refreshKey: `again-${index}` });
    await act(async () => reads.at(-1).resolve("b"));
    assert.deepEqual(state(), { value: "b", failed: false });
  }
});

test("a caller that cannot show the failure gets no stale value", async () => {
  const { reads, seen, mount, PlainProbe } = await resourceFixture();
  const update = await mount(PlainProbe, { path: "/a", refreshKey: 1 });
  await act(async () => reads[0].resolve("one"));
  assert.equal(seen.plain, "one");
  await update({ path: "/a", refreshKey: 2 });
  await act(async () => reads[1].reject(failure(500)));
  assert.equal(seen.plain, null);
});

async function phoneFixture() {
  const reads = [];
  const seen = {};
  let poll = noop;
  const { useRunPage } = load("mobile/useRunPage.ts", {
    mobileApi: { loadRun: (runId) => { const read = { runId, ...deferred() }; reads.push(read); return read.promise; } },
    mobileRuns: { isFinished: (status) => status === "completed" },
    pullToRefresh: { useRefreshEvent: noop },
  }, { window: { setInterval: (callback) => { poll = callback; return 1; }, clearInterval: noop, scrollTo: noop } });
  function Probe({ runId }) {
    seen.page = useRunPage(runId);
    return null;
  }
  const view = await render(Probe, { runId: "r1" });
  return {
    reads, seen,
    poll: () => act(async () => { poll(); }),
    answer: (index, status) => act(async () => reads[index].resolve({ run: { id: reads[index].runId, status } })),
    fail: (index, status) => act(async () => reads[index].reject(failure(status))),
    acted: (status) => act(async () => seen.page.acted({ id: "r1", status })),
    show: (runId) => act(async () => view.update(createElement(Probe, { runId }))),
  };
}

test("a poll started before the answer does not bring the answered decision back", async () => {
  const page = await phoneFixture();
  await page.answer(0, "waiting");
  await page.poll();
  await page.poll();
  await page.acted("running");
  await page.answer(1, "waiting");
  await page.fail(2, 500);
  assert.equal(page.seen.page.run.status, "running");
  assert.equal(page.seen.page.error, "");
  assert.match(page.seen.page.sent, /^Sent\./);
  await page.poll();
  await page.answer(3, "waiting-again");
  assert.equal(page.seen.page.run.status, "waiting-again");
});

test("slow polls still apply in order, and only a newer failure is shown", async () => {
  const page = await phoneFixture();
  await page.poll();
  await page.poll();
  await page.answer(0, "first");
  assert.equal(page.seen.page.run.status, "first");
  await page.answer(2, "third");
  await page.fail(1, 500);
  assert.equal(page.seen.page.run.status, "third");
  assert.equal(page.seen.page.error, "");
  await page.poll();
  await page.fail(3, 404);
  assert.equal(page.seen.page.error, "This run is not there or not yours to see.");
  await page.acted("running");
  assert.equal(page.seen.page.error, "");
});

test("a read of the previous run is ignored after the run changes", async () => {
  const page = await phoneFixture();
  await page.show("r2");
  await page.answer(0, "old");
  assert.equal(page.seen.page.run, null);
  await page.answer(1, "running");
  assert.equal(page.seen.page.run.id, "r2");
});

test("a refused phone refresh removes the previous run and its actions", async () => {
  for (const status of [401, 403, 404]) {
    const page = await phoneFixture();
    await page.answer(0, "waiting");
    await page.poll();
    await page.fail(1, status);
    assert.equal(page.seen.page.run, null);
    assert.ok(page.seen.page.error);
  }
});
