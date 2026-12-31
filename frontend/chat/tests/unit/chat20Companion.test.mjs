// Run: node --import ./tests/unit/register-ts.mjs --test tests/unit/chat20Companion.test.mjs
import assert from "node:assert/strict";
import { test } from "node:test";
import { act, flush, load, noop, render, text } from "./renderGuardHarness.mjs";
import { readAttention } from "../../src/chat/companion/companionRead.ts";
import { companionLabel } from "../../src/chat/companion/companionModel.ts";
import { attentionCount, nowGroups } from "../../src/chat/companion/companionNowGroups.ts";
import { orderJobs, readJobs } from "../../src/chat/companion/companionJobModel.ts";
import { orderPool, readPool } from "../../src/chat/companion/companionPoolModel.ts";

const byTestId = (view, id) => view.root.findAll((node) => typeof node.type === "string" && node.props["data-testid"] === id);
const button = (view, label) => view.root.findAll((node) => node.type === "button" && text(node) === label)[0];
const reply = (status, body) => ({ ok: status < 400, status, statusText: String(status), json: async () => body });
const windowStub = {
  location: { origin: "http://localhost", search: "", href: "http://localhost/chat" },
  localStorage: { getItem: () => null, setItem: noop }, addEventListener: noop, removeEventListener: noop,
};

function timers() {
  const active = new Map();
  let next = 0;
  return {
    globals: {
      setInterval: (callback) => { next += 1; active.set(next, callback); return next; },
      clearInterval: (id) => active.delete(id),
    },
    active,
    run: () => act(async () => { for (const callback of [...active.values()]) callback(); }),
  };
}

const run = (id, state, extra = {}) => ({ id, state, title: id, status: "running", ...extra });
const PROBLEM = { key: "run:r-red:1", kind: "problem", id: "r-red", title: "Tests failed", severity: "warning", run: { id: "r-red" } };
const QUESTION = { key: "question:q1", kind: "question", id: "q1", title: "Which branch?", severity: "action", session_id: "s-q" };
const DONE = { key: "done:r-done", kind: "done", id: "r-done", title: "Release notes", severity: "info", run: { id: "r-done" } };

test("a run without its own card is still an open decision or a problem, and never shown twice", () => {
  const attention = readAttention({ items: [PROBLEM, QUESTION, DONE], running: [
    run("r-red", "problem"), run("r-asks", "needs_you", { session_id: "s-q" }), run("r-waits", "needs_you"),
    run("r-lost", "problem"), run("r-stopped", "problem", { status: "stopped" }), run("r-works", "working"),
    run("r-done", "problem"),
  ] });
  const groups = nowGroups(attention.items, attention.running);
  const keys = (runs) => runs.map((entry) => entry.key).join();
  assert.equal(keys(groups.waitingRuns), "r-waits", "the question already stands for its session");
  assert.equal(keys(groups.problemRuns), "r-lost,r-done");
  assert.equal(keys(groups.running), "r-works");
  assert.equal(groups.done.length, 0, "a run in problem is not done as well");
  assert.equal(attentionCount(attention), 5);
  assert.equal(companionLabel(attention), "Octryx: 2 needs you, 1 working, 3 problems");
  assert.equal(attentionCount(null), 0);
});

test("jobs list open decisions, problems, running, then finished and stopped; equal states keep the server's order", () => {
  const job = (id, state, status = "running") => ({ run_id: id, state, status });
  const jobs = readJobs({ jobs: [job("done", "done", "completed"), job("stopped", "problem", "stopped"), job("work-1", "working"),
    job("red", "problem", "paused"), job("work-2", "working"), job("ask", "needs_you", "waiting")] });
  assert.equal(orderJobs(jobs).map((entry) => entry.runId).join(), "ask,red,work-1,work-2,done,stopped");
  assert.equal(jobs[0].runId, "done", "the given list stays unchanged");
});

const entry = (id, ready, createdAt, extra = {}) => ({ id, session_id: `s-${id}`, title: `Session ${id}`, can_run_now: ready,
  needs: { engine: "codex", profile: "governed" }, created_at: createdAt, ...extra });

test("the pool lists what can run now first, the longest waiting on top, each entry once", () => {
  const pool = readPool({ entries: [entry("blocked", false, "2026-12-01T08:00:00Z"), entry("undated", true, null),
    entry("new", true, "2026-12-01T10:00:00Z"), entry("old", true, "2026-12-01T09:00:00Z"), entry("old", true, "2026-12-01T09:00:00Z")] });
  assert.equal(orderPool(pool).map((item) => item.id).join(), "old,new,undated,blocked");
});

async function renderPanel(props) {
  const clock = timers();
  const { CompanionPanel } = load("chat/companion/CompanionPanel.tsx", {}, { ...clock.globals, window: windowStub });
  return render(CompanionPanel, { attention: null, problem: null, onClose: noop, onDone: noop, onOpenAgents: noop,
    footer: { userId: "u1", notificationApi: null }, watchJob: noop, ...props });
}

test("Now claims nothing before the first answer and offers a retry when it failed", async () => {
  const loading = await renderPanel({});
  assert.match(text(byTestId(loading, "octryx-now-loading")[0]), /Loading/);
  assert.equal(byTestId(loading, "octryx-needs").length, 0);
  act(() => loading.unmount());

  let retries = 0;
  const failed = await renderPanel({ problem: "Could not be loaded.", onRetry: () => { retries += 1; } });
  assert.equal(byTestId(failed, "octryx-needs").length + byTestId(failed, "octryx-now-loading").length, 0);
  await act(async () => button(failed, "Try again").props.onClick());
  assert.equal(retries, 1);
  act(() => failed.unmount());

  const stale = await renderPanel({ problem: "Could not be loaded.", attention: readAttention({ items: [QUESTION] }) });
  assert.match(text(byTestId(stale, "octryx-stale")[0]), /last loaded/);
  assert.equal(byTestId(stale, "octryx-item").length, 1, "the last answer stays readable");
  act(() => stale.unmount());
});

test("Now puts runs that wait or failed before the running ones and opens a run's chat", async () => {
  const calls = [];
  const attention = readAttention({ items: [DONE], running: [run("r-works", "working"),
    run("r-lost", "problem", { status: "paused", pause_reason: "runtime_failed" }), run("r-waits", "needs_you", { session_id: "s-1" })] });
  const view = await renderPanel({ attention, onOpenSession: (id) => calls.push(id), onClose: () => calls.push("closed") });
  assert.equal(view.root.findAll((node) => node.type === "h3").map(text).join("|"),
    "Needs you (1)|Problems (1)|Running (1)|Done in the last 3 days (1)");
  assert.match(text(byTestId(view, "octryx-problems")[0]), /Paused: the run location failed/);
  assert.equal(byTestId(view, "octryx-run-open").length, 1, "only a run with a chat offers one");
  await act(async () => byTestId(view, "octryx-run-open")[0].props.onClick());
  assert.equal(calls.join(), "closed,s-1");
  act(() => view.unmount());
});

async function renderPool(answer) {
  const clock = timers();
  const { CompanionPool } = load("chat/companion/CompanionPool.tsx", {}, { ...clock.globals, window: windowStub, fetch: async (...args) => answer(...args) });
  return { view: await render(CompanionPool, {}), clock };
}
const settle = async () => { await flush(); await flush(); await flush(); };

test("a pool that failed to load is not called empty; retry and the poll bring it back", async () => {
  let current = reply(500, { detail: "The pool is down." });
  const { view, clock } = await renderPool(() => current);
  await settle();
  const alert = view.root.find((node) => node.props.role === "alert" && typeof node.type === "string");
  assert.match(text(alert), /The pool is down\./);
  assert.doesNotMatch(text(view.root), /No session waits/);
  current = reply(200, { entries: [entry("a", true, null)] });
  await act(async () => button(view, "Retry").props.onClick());
  await settle();
  assert.equal(byTestId(view, "octryx-pool-entry").length, 1);
  assert.equal(byTestId(view, "octryx-pool-take")[0].props["aria-label"], "Take over: Session a");
  current = reply(200, { entries: [] });
  await clock.run();
  await settle();
  assert.match(text(view.root), /No session waits in the pool\./);
  current = reply(200, { unexpected: true });
  await clock.run();
  await settle();
  assert.doesNotMatch(text(view.root), /No session waits/, "an unreadable answer is not an empty pool");
  act(() => view.unmount());
  assert.equal(clock.active.size, 0, "no poll after closing");
});

test("a server without the pool says so and offers no action", async () => {
  const { view } = await renderPool(() => reply(404, { detail: "Not Found" }));
  await settle();
  assert.equal(text(byTestId(view, "octryx-pool-unavailable")[0]), "The session pool is not available here.");
  assert.equal(view.root.findAll((node) => node.type === "button").length, 0);
  act(() => view.unmount());
});
