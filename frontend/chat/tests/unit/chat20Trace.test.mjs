// Run: node --import ./tests/unit/register-ts.mjs --test tests/unit/chat20Trace.test.mjs
import assert from "node:assert/strict";
import { test } from "node:test";
import { act, box, load, noop, render, text } from "./renderGuardHarness.mjs";

const byClass = (root, name) => root.findAll((node) => typeof node.type === "string"
  && typeof node.props?.className === "string" && node.props.className.split(" ").includes(name));
const event = (id, status, createdAt, extra = {}) => ({
  id, toolName: "read_file", parameters: {}, result: null, status, createdAt, ...extra,
});
const documentStub = { activeElement: null, addEventListener: noop, removeEventListener: noop };

async function renderDrawer(events, extra = {}) {
  const seen = {};
  const { TraceDrawer } = load("chat/traceDrawer.tsx", {
    traceToolEventList: { ToolEventList: (props) => { seen.events = props.events; return null; } },
    traceTurnDiffUi: { TraceTurnDiffSection: box("diff") },
    traceWorkflowChecksPanel: { TraceWorkflowChecksPanel: box("checks") },
    traceWorkflowRoutingPanel: { TraceWorkflowRoutingPanel: box("routing") },
  }, { document: documentStub });
  const view = await render(TraceDrawer, { open: true, events, onClose: noop, ...extra });
  return { view, seen };
}

const trace = (extra = {}) => ({
  id: "t1", provider: "p", model: "m", inputMessages: [], contextSnapshot: {}, toolTrace: [], rawOutput: {},
  usage: {}, createdAt: null, ...extra,
});
const ready = (state, reason, next = null) => ({ status: "ready", summary: {
  state, stateReason: { code: null, source: null, text: reason },
  nextAction: next ? { kind: "retry", label: next } : { kind: "none", label: null },
} });

async function renderModal(props) {
  const { TurnTraceModal } = load("chat/traceTurnTraceModal.tsx", {
    TurnExecutionDetailsSection: { TurnExecutionDetailsSection: box("details") },
  }, { navigator: {} });
  return render(TurnTraceModal, { open: true, onClose: noop, ...props });
}

test("the drawer names the failed calls before everything else and lists the steps oldest first", async () => {
  const { view, seen } = await renderDrawer([
    event("c", "success", "2026-12-01T10:00:03Z"),
    event("b", "failed", "2026-12-01T10:00:02", { durationMs: 1500, result: { message: "File not found" } }),
    event("a", "denied", "2026-12-01T10:00:01Z", { result: { error: "Not permitted" } }),
  ], { turnDiff: {}, canInspectSetup: true });
  const body = byClass(view.root, "trace-drawer__body")[0];
  assert.equal(byClass(body.children[0], "trace-outcome").length, 1);
  const outcome = byClass(view.root, "trace-outcome")[0];
  assert.match(text(outcome), /2 of 3 tool calls did not complete/);
  assert.deepEqual(byClass(outcome, "trace-outcome__issue").map(text),
    ["Read FileDeniedNot permitted", "Read FileError1.5 sFile not found"]);
  assert.equal(seen.events.map((item) => item.id).join(), "a,b,c");
  act(() => view.unmount());
});

test("the drawer never claims a successful run and names pending work", async () => {
  const label = async (...statuses) => {
    const { view } = await renderDrawer(statuses.map((status, index) => event(String(index), status, null)));
    const shown = text(byClass(view.root, "ds-status")[0]);
    act(() => view.unmount());
    return shown;
  };
  assert.equal(await label("success"), "No failed tool calls");
  assert.equal(await label("success", "running"), "1 tool call in progress");
  assert.equal(await label("running", "awaiting_approval"), "1 tool call waiting for approval");
});

test("internal tools stay hidden and unknown times keep the given order", async () => {
  const internal = await renderDrawer([event("x", "failed", null, { toolName: "release_context" })]);
  assert.equal(byClass(internal.view.root, "trace-outcome").length, 0);
  act(() => internal.view.unmount());
  const { view, seen } = await renderDrawer([event("b", "success", "2026-12-01T10:00:02Z"), event("a", "success", null)]);
  assert.equal(seen.events.map((item) => item.id).join(), "b,a");
  act(() => view.unmount());
});

test("many failures show the latest five and say how many are left out", async () => {
  const events = Array.from({ length: 7 }, (_, index) => event(String(index), "error", null, { result: { message: `m${index}` } }));
  const { view } = await renderDrawer(events);
  const issues = byClass(view.root, "trace-outcome__issue").map(text);
  assert.equal(issues.length, 5);
  assert.match(issues[4], /m6$/);
  assert.match(text(byClass(view.root, "trace-outcome")[0]), /2 earlier problems are in the steps below/);
  act(() => view.unmount());
});

test("the drawer diff is collapsed unless a command failed or a policy denied something", async () => {
  const isOpen = async (turnDiff) => {
    const { view } = await renderDrawer([], { turnDiff });
    const open = byClass(view.root, "trace-drawer__section--diff")[0].props.open;
    act(() => view.unmount());
    return open;
  };
  assert.equal(await isOpen({ file_changes: [{ path: "a", action: "deleted" }] }), false);
  assert.equal(await isOpen({ commands: [{ command: "x", status: "failed" }] }), true);
  assert.equal(await isOpen({ policy_events: [{ action: "deny" }] }), true);
});

test("the modal shows outcome, reason, next action and errors before the steps", async () => {
  const view = await renderModal({
    executionSummary: ready("failed", "The turn failed.", "Send the request again."),
    trace: trace({
      contextSnapshot: { decision_timeline: [
        { index: 2, phase: "run", title: "Second", status: "failed", detail: "Limit reached" },
        { index: 1, phase: "gate", title: "First", status: "ok" },
      ] },
      rawOutput: { runtime_attempts: [
        { provider: "alpha", model: "one", status: "failed", error: "Unavailable", duration_ms: 1200 },
        { provider: "beta", model: "two", status: "success", duration_ms: 300 },
      ] },
    }),
  });
  const stack = byClass(view.root, "turn-trace-modal__stack")[0];
  const shown = text(stack);
  assert.match(shown, /^OutcomeFailedThe turn failed\.Next: Send the request again\./);
  assert.deepEqual(byClass(stack, "trace-outcome__issue").map(text),
    ["SecondErrorLimit reached", "alpha / oneError1.2 sUnavailable"]);
  assert.deepEqual(byClass(stack, "turn-decision-timeline__title").map(text), ["First", "Second"]);
  assert.deepEqual(byClass(stack, "fdy-list__row").map((row) => byClass(row, "fdy-list__value").map(text)),
    [["alpha / one", "Error", "1.2 s"], ["beta / two", "OK", "300 ms"]]);
  assert.ok(shown.indexOf("Limit reached") < shown.indexOf("Decision Timeline"));
  act(() => view.unmount());
});

test("a finished turn stays unverified; without a summary no outcome is invented", async () => {
  const finished = await renderModal({ trace: trace(), executionSummary: ready("finished_unverified", "Finished.") });
  const label = byClass(finished.root, "ds-status")[0];
  assert.equal(text(label), "Finished, unverified");
  assert.equal(label.props["data-tone"], "neutral");
  act(() => finished.unmount());
  for (const executionSummary of [undefined, { status: "loading" }, { status: "error" }]) {
    const view = await renderModal({ trace: trace(), executionSummary });
    assert.equal(byClass(view.root, "trace-outcome").length, 0);
    assert.equal(view.root.findAllByProps({ "data-testid": "details" }).length, executionSummary ? 1 : 0);
    act(() => view.unmount());
  }
});

test("raw data is collapsed and complete", async () => {
  const view = await renderModal({ trace: trace({ rawOutput: { answer: "raw-value" } }) });
  const raw = byClass(view.root, "trace-raw");
  assert.deepEqual(raw.map((node) => text(node.findByType("summary"))), ["Input", "Context", "Tools", "Output", "Usage"]);
  for (const node of raw) {
    assert.equal(node.type, "details");
    assert.ok(!node.props.open);
  }
  assert.match(text(raw[3]), /raw-value/);
  act(() => view.unmount());
});
