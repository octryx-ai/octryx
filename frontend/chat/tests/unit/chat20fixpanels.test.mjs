// Run: node --import ./tests/unit/register-ts.mjs --test tests/unit/chat20fixpanels.test.mjs
import assert from "node:assert/strict";
import { test } from "node:test";
import { createElement } from "react";
import TestRenderer from "react-test-renderer";
import { act, box, flush, load, noop, render, text } from "./renderGuardHarness.mjs";
import { readAttention } from "../../src/chat/companion/companionRead.ts";

const byTestId = (view, id) => view.root.findAll((node) => typeof node.type === "string" && node.props["data-testid"] === id);
const settle = async () => { await flush(); await flush(); await flush(); };
const deferred = () => {
  const result = {};
  result.promise = new Promise((resolve, reject) => Object.assign(result, { resolve, reject }));
  return result;
};
const windowStub = {
  location: { origin: "http://localhost", search: "", href: "http://localhost/chat" },
  localStorage: { getItem: () => null, setItem: noop }, addEventListener: noop, removeEventListener: noop,
};
const reply = (body) => ({ ok: true, status: 200, statusText: "OK", json: async () => body });

async function takeOver() {
  const claim = deferred();
  const opened = [];
  let reads = 0;
  const { CompanionPool } = load("chat/companion/CompanionPool.tsx", {}, {
    window: windowStub, setInterval: () => 1, clearInterval: noop,
    fetch: async (_url, init) => {
      if (init?.method === "POST") return claim.promise;
      reads += 1;
      return reply({ entries: [{ id: "a", session_id: "s-a", title: "Session a", can_run_now: true,
        needs: { engine: "codex", profile: "governed" }, created_at: null }] });
    },
  });
  const view = await render(CompanionPool, { onOpenSession: (id) => opened.push(id) });
  await settle();
  await act(async () => byTestId(view, "octryx-pool-take")[0].props.onClick());
  return { view, claim, opened, reads: () => reads };
}

test("a takeover opens its chat while the pool is shown, and never after it was closed", async () => {
  const shown = await takeOver();
  shown.claim.resolve(reply({}));
  await settle();
  assert.deepEqual(shown.opened, ["s-a"]);
  act(() => shown.view.unmount());

  const closed = await takeOver();
  const before = closed.reads();
  act(() => closed.view.unmount());
  closed.claim.resolve(reply({}));
  await settle();
  assert.deepEqual(closed.opened, []);
  assert.equal(closed.reads(), before, "a closed pool is not read again");
});

async function answerable() {
  const pending = new Map();
  const seen = {};
  const done = [];
  let next = 0;
  const { CompanionPanel } = load("chat/companion/CompanionPanel.tsx", {
    CompanionSection: { CompanionSection: (props) => { seen.accept = props.onAccepted ?? seen.accept; seen.answer = props.onAnswered ?? seen.answer; return null; } },
  }, {
    window: windowStub, setInterval: () => 1, clearInterval: noop,
    setTimeout: (callback) => { next += 1; pending.set(next, callback); return next; },
    clearTimeout: (id) => pending.delete(id),
  });
  const question = (id) => ({ key: `question:${id}`, kind: "question", id, title: id, severity: "action", session_id: `s-${id}` });
  const view = await render(CompanionPanel, {
    attention: readAttention({ items: [question("q1"), question("q2")] }), problem: null, onClose: noop,
    onOpenSession: (id) => done.push(id), onDone: (key) => done.push(key), onOpenAgents: noop, footer: { userId: "u1", notificationApi: null }, watchJob: noop,
  });
  return { view, pending, seen, done };
}

test("closing the panel finishes answered cards at once, each exactly once", async () => {
  const { view, pending, seen, done } = await answerable();
  await act(async () => seen.answer("question:q1"));
  await act(async () => seen.answer("question:q2"));
  assert.deepEqual(done, [], "the cards still say Answered");
  await act(async () => { const [id, callback] = [...pending][0]; pending.delete(id); callback(); });
  assert.deepEqual(done, ["question:q1"]);
  act(() => view.unmount());
  assert.deepEqual(done, ["question:q1", "question:q2"]);
  assert.equal(pending.size, 0);
});

test("an answer accepted after the panel closed is finished without waiting", async () => {
  const { view, pending, seen, done } = await answerable();
  act(() => view.unmount());
  seen.accept("late-chat");
  seen.answer("question:q1");
  assert.deepEqual(done, ["question:q1"]);
  assert.equal(pending.size, 0);
});

const checksReply = (key) => ({ results: [{ id: key, workflow_key: key, runtime: "chat", state: "passed", results: [] }] });

test("workflow checks drop the previous session's result while loading and after a failed read", async () => {
  const reads = [];
  const { TraceWorkflowChecksPanel } = load("chat/traceWorkflowChecksPanel.tsx", {
    chatApiClient: { readJson: () => { const read = deferred(); reads.push(read); return read.promise; } },
  });
  const view = await render(TraceWorkflowChecksPanel, { sessionId: "s1", open: true });
  const show = (sessionId) => act(async () => view.update(createElement(TraceWorkflowChecksPanel, { sessionId, open: true })));
  await act(async () => reads[0].resolve(checksReply("first-flow")));
  assert.match(text(view.root), /first-flow/);

  await show("s2");
  assert.doesNotMatch(text(view.root), /first-flow/);
  assert.match(text(view.root), /Loading check results/);
  assert.doesNotMatch(text(view.root), /No workflow with checks/, "nothing is claimed before the answer");
  await act(async () => reads[1].reject(new Error("Unavailable")));
  await settle();
  assert.doesNotMatch(text(view.root), /first-flow|Loading/);
  assert.match(text(view.root), /Unavailable/);

  await show("s3");
  assert.doesNotMatch(text(view.root), /Unavailable/, "the old error goes as well");
  await act(async () => reads[2].resolve({ results: [] }));
  await settle();
  assert.match(text(view.root), /No workflow with checks ran in this session\./);
  act(() => view.unmount());
});

function page() {
  const listeners = new Set();
  const document = {
    activeElement: null, over: [],
    addEventListener: (_type, listener) => listeners.add(listener),
    removeEventListener: (_type, listener) => listeners.delete(listener),
    querySelector: (selector) => document.over.find((name) => selector.includes(name)) ?? null,
  };
  const element = (name, visible = true) => {
    const node = { name, checkVisibility: () => visible, focus: () => { document.activeElement = node; } };
    return node;
  };
  const items = [element("close"), element("summary"), element("folded", false), element("last"), element("folded-end", false)];
  const panel = { ...element("panel"), querySelectorAll: () => items };
  panel.focus = () => { document.activeElement = panel; };
  const opener = element("opener");
  opener.focus();
  const press = (key, shiftKey = false) => {
    let prevented = false;
    const event = { key, shiftKey, get defaultPrevented() { return prevented; }, preventDefault() { prevented = true; } };
    act(() => listeners.forEach((listener) => listener(event)));
    return prevented;
  };
  return { document, listeners, panel, opener, element, press, focused: () => document.activeElement?.name };
}

const modal = (document) => load("chat/traceTurnTraceModal.tsx", {
  TurnExecutionDetailsSection: { TurnExecutionDetailsSection: box("details") },
}, { document, navigator: {} }).TurnTraceModal;
const drawer = (document) => load("chat/traceDrawer.tsx", {
  traceWorkflowRoutingPanel: { TraceWorkflowRoutingPanel: box("routing") },
}, { document, navigator: {} }).TraceDrawer;
const TRACE = { id: "t1", model: "m", inputMessages: [], contextSnapshot: {}, toolTrace: [], rawOutput: {}, usage: {} };

function open(component, target) {
  const props = { open: true, onClose: noop, trace: TRACE, events: [] };
  let view;
  act(() => {
    view = TestRenderer.create(createElement(component, props),
      { createNodeMock: (node) => (node.props.role === "dialog" ? target.panel : null) });
  });
  return { view, close: () => act(() => view.update(createElement(component, { ...props, open: false }))) };
}

for (const [name, build] of [["modal", modal], ["drawer", drawer]]) {
  test(`the trace ${name} takes focus, keeps Tab inside and returns focus on close`, () => {
    const target = page();
    const { view, close } = open(build(target.document), target);
    assert.equal(view.root.findByProps({ role: "dialog" }).props.tabIndex, -1);
    assert.equal(target.focused(), "panel");
    const forward = ["close", "summary", "last", "close"];
    for (const expected of forward) {
      assert.equal(target.press("Tab"), true);
      assert.equal(target.focused(), expected, "folded content is skipped");
    }
    target.press("Tab", true);
    assert.equal(target.focused(), "last");
    target.element("behind").focus();
    target.press("Tab");
    assert.equal(target.focused(), "close", "focus behind the dialog comes back");
    close();
    assert.equal(target.focused(), "opener");
    assert.equal(target.listeners.size, 0);
    act(() => view.unmount());
  });
}

test("the drawer leaves Tab to a dialog or an artifact preview laid over it", () => {
  const target = page();
  const { view } = open(drawer(target.document), target);
  for (const over of [".admin-modal", "alertdialog", ".artifact-preview"]) {
    target.document.over = [over];
    assert.equal(target.press("Tab"), false, over);
    assert.equal(target.focused(), "panel");
  }
  target.document.over = [];
  assert.equal(target.press("Tab"), true);
  act(() => view.unmount());
});
