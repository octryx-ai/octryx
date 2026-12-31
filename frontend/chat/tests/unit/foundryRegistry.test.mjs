// Run: node --import ./tests/unit/register-ts.mjs --test tests/unit/foundryRegistry.test.mjs
import assert from "node:assert/strict";
import { existsSync, readdirSync, readFileSync } from "node:fs";
import { test } from "node:test";
import { createElement, forwardRef, lazy, memo, useState } from "react";
import TestRenderer from "react-test-renderer";

globalThis.IS_REACT_ACT_ENVIRONMENT = true;
const { act } = TestRenderer;
const { createHostSlot, createSlot, SlotOutlet } = await import("../../src/foundry/registry.ts");

const View = () => null;
const item = (over = {}) => ({
  id: "sample.item", version: 1, slot: "sample.slot", scope: "both", requires: [], View, ...over,
});
const slot = (contributions = [item()], over = {}) => ({
  name: "sample.slot", scope: "both", requires: [], contributions, ...over,
});
const context = (over = {}) => ({
  workspaceId: "workspace-a", capabilities: [], surface: "desktop", ...over,
});
const ids = (registry, ctx) => registry.resolve(ctx).map((entry) => entry.id);

function render(element) {
  let renderer;
  act(() => { renderer = TestRenderer.create(element); });
  return renderer;
}

test("resolves contributions in registration order", () => {
  const registry = createSlot(slot([item({ id: "second" }), item({ id: "first" })]));
  assert.deepEqual(ids(registry, context()), ["second", "first"]);
  assert.deepEqual(ids(createSlot(slot([])), context()), []);
});

test("rejects malformed slot specs", () => {
  for (const spec of [null, undefined, [], "slot"]) {
    assert.throws(() => createSlot(spec), /Invalid slot: spec must be an object/);
  }
  assert.throws(() => createSlot(slot([], { name: "bad name" })), /name must be a stable identifier/);
  assert.throws(() => createSlot(slot([], { scope: "tenant" })), /scope must be/);
  assert.throws(() => createSlot(slot([], { requires: undefined })), /requires must be an array/);
  assert.throws(() => createSlot(slot({})), /contributions must be an array/);
});

test("rejects malformed contributions", () => {
  const cases = [
    [null, /contributions\[0\] must be an object/],
    [item({ id: "" }), /id must be a stable identifier/],
    [item({ id: " padded" }), /id must be a stable identifier/],
    [item({ id: 7 }), /id must be a stable identifier/],
    [item({ version: 2 }), /version must be 1/],
    [item({ version: "1" }), /version must be 1/],
    [item({ slot: "other.slot" }), /slot must be "sample.slot"/],
    [item({ scope: undefined }), /scope must be/],
    [item({ requires: "read" }), /requires must be an array/],
    [item({ requires: [""] }), /requires must be an array/],
    [item({ requires: new Array(1) }), /requires must be an array/],
    [item({ requires: ["read", "read"] }), /requires contains duplicates/],
    [item({ View: "script" }), /View must be a React component/],
    [item({ View: createElement("div") }), /View must be a React component/],
    [item({ View: {} }), /View must be a React component/],
  ];
  for (const [entry, expected] of cases) {
    assert.throws(() => createSlot(slot([entry])), expected);
  }
  assert.throws(() => createSlot(slot(new Array(1))), /contributions\[0\] must be an object/);
});

test("rejects a contribution whose scope can never match its slot", () => {
  assert.throws(
    () => createSlot(slot([item({ scope: "global" })], { scope: "workspace" })),
    /scope "global" is incompatible with slot scope "workspace"/,
  );
});

test("reports every problem once, including repeated duplicate ids", () => {
  assert.throws(
    () => createSlot(slot([item(), item(), item(), item({ id: "other", version: 3 })])),
    (error) => {
      assert.equal(error.message.split('duplicate contribution id "sample.item"').length - 1, 1);
      assert.match(error.message, /contributions\[3\]\.version must be 1/);
      return true;
    },
  );
});

test("accepts memo and forwardRef components", () => {
  const registry = createSlot(slot([
    item({ id: "memo", View: memo(View) }),
    item({ id: "forward", View: forwardRef(() => null) }),
  ]));
  assert.deepEqual(ids(registry, context()), ["memo", "forward"]);
});

test("matches scope against the presence of a workspace", () => {
  const entries = [
    item({ id: "workspace", scope: "workspace" }),
    item({ id: "global", scope: "global" }),
    item({ id: "both" }),
  ];
  const registry = createSlot(slot(entries));
  assert.deepEqual(ids(registry, context()), ["workspace", "both"]);
  assert.deepEqual(ids(registry, context({ workspaceId: null })), ["global", "both"]);
  const limited = createSlot(slot([item()], { scope: "workspace" }));
  assert.deepEqual(ids(limited, context({ workspaceId: null })), []);
});

test("requires every host and contribution capability by exact match", () => {
  const registry = createSlot(slot([item({ requires: ["item:write"] })], { requires: ["host:read"] }));
  for (const capabilities of [[], ["item:write"], ["host:read"], ["*"], ["host:read", "item:writer"]]) {
    assert.deepEqual(ids(registry, context({ capabilities })), []);
  }
  assert.deepEqual(ids(registry, context({ capabilities: ["host:read", "item:write"] })), ["sample.item"]);
});

const malformedContexts = [
  null, undefined, [], "context", {},
  context({ workspaceId: undefined }), context({ workspaceId: "" }), context({ workspaceId: "  " }),
  context({ workspaceId: 1 }), context({ surface: "tablet" }), context({ capabilities: undefined }),
  context({ capabilities: "read" }), context({ capabilities: ["read", null] }),
  context({ capabilities: new Array(1) }),
];

test("malformed contexts resolve to nothing", () => {
  const registry = createSlot(slot());
  for (const ctx of malformedContexts) assert.deepEqual(registry.resolve(ctx), []);
});

test("keeps an immutable snapshot of the registration", () => {
  const entry = item({ requires: ["read"] });
  const spec = slot([entry], { requires: ["host"] });
  const registry = createSlot(spec);
  entry.requires.length = 0;
  entry.id = "changed";
  spec.requires.length = 0;
  spec.contributions.push(item({ id: "late" }));
  assert.deepEqual(ids(registry, context()), []);
  const resolved = registry.resolve(context({ capabilities: ["host", "read"] }));
  assert.deepEqual(resolved.map((value) => value.id), ["sample.item"]);
  for (const value of [registry, resolved, resolved[0], resolved[0].requires]) {
    assert.ok(Object.isFrozen(value));
  }
});

test("SlotOutlet passes value props and the host context", () => {
  let received;
  const Probe = (props) => { received = props; return createElement("span", null, props.label); };
  const registry = createSlot(slot([item({ View: Probe })]));
  const ctx = context();
  const view = render(createElement(SlotOutlet, {
    registry, context: ctx, value: { label: "Hello", context: "spoofed" },
  }));
  assert.deepEqual(view.toJSON().children, ["Hello"]);
  assert.equal(received.context, ctx);
  act(() => view.unmount());
});

test("SlotOutlet renders nothing for denied or malformed contexts", () => {
  const Probe = () => createElement("span");
  const registry = createSlot(slot([item({ requires: ["read"], View: Probe })]));
  for (const ctx of [context(), ...malformedContexts]) {
    const view = render(createElement(SlotOutlet, { registry, context: ctx, value: {} }));
    assert.equal(view.toJSON(), null);
    act(() => view.unmount());
  }
});

test("SlotOutlet keeps state on value changes and resets it on identity changes", () => {
  let setDraft;
  const Draft = () => {
    const [draft, update] = useState("initial");
    setDraft = update;
    return createElement("span", null, draft);
  };
  const registry = createSlot(slot([item({ View: Draft })]));
  const other = createSlot(slot([item({ id: "other", View: Draft })]));
  const element = (ctx, value = {}, source = registry) =>
    createElement(SlotOutlet, { registry: source, context: ctx, value });
  const view = render(element(context()));
  const text = () => view.toJSON().children[0];
  const edit = () => act(() => setDraft("edited"));
  const show = (...args) => act(() => view.update(element(...args)));

  edit();
  show(context({ capabilities: ["read"] }), { label: "new" });
  assert.equal(text(), "edited");
  show(context({ workspaceId: "null" }));
  assert.equal(text(), "initial");
  edit();
  show(context({ workspaceId: null }));
  assert.equal(text(), "initial");
  edit();
  show(context({ workspaceId: null, surface: "phone" }));
  assert.equal(text(), "initial");
  edit();
  show(context({ workspaceId: null, surface: "phone" }), {}, other);
  assert.equal(text(), "initial");
  act(() => view.unmount());
});

const label = (text) => () => createElement("span", null, text);
const outlet = (registry, ctx = context()) => createElement(SlotOutlet, { registry, context: ctx, value: {} });
const output = (view) => JSON.stringify(view.toJSON());

// React logs every caught render error; keep the expected ones out of the test output.
async function quietly(run) {
  const original = console.error;
  console.error = () => {};
  try { await run(); } finally { console.error = original; }
}

test("createHostSlot quarantines invalid entries and every colliding id", () => {
  const registry = createHostSlot(slot([
    item({ id: "same" }), item({ id: "good" }), undefined, item({ id: "same" }),
    item({ id: "old", version: 2 }), item({ id: "bad id" }),
    // An otherwise invalid entry still makes its id ambiguous.
    item({ id: "mixed" }), item({ id: "mixed", View: undefined }),
  ]));
  assert.deepEqual(ids(registry, context()), ["good"]);
  assert.deepEqual(registry.rejected(context()), ["same", "entry 3", "old", "entry 6", "mixed"]);
  // The host definition itself stays strict.
  assert.throws(() => createHostSlot(slot([], { name: "bad name" })), /name must be a stable identifier/);
  assert.throws(() => createHostSlot(slot({})), /contributions must be an array/);
});

test("SlotOutlet reports quarantined entries next to the remaining views", () => {
  const registry = createHostSlot(slot([
    item({ id: "good", View: label("Good view") }), item({ id: "broken", View: "secret detail" }),
  ]));
  const view = render(outlet(registry));
  assert.match(output(view), /Good view/);
  assert.match(output(view), /Unavailable extension views: broken/);
  assert.doesNotMatch(output(view), /secret detail|must be/);
  act(() => view.unmount());
});

test("quarantined entries are reported only where the host slot is allowed", () => {
  const registry = createHostSlot(slot([null], { requires: ["read"] }));
  for (const ctx of [context(), ...malformedContexts]) {
    assert.deepEqual(registry.rejected(ctx), []);
    const view = render(outlet(registry, ctx));
    assert.equal(view.toJSON(), null);
    act(() => view.unmount());
  }
  const view = render(outlet(registry, context({ capabilities: ["read"] })));
  assert.match(output(view), /Unavailable extension views: entry 1/);
  act(() => view.unmount());
});

test("a throwing view is contained, hides its error and can be retried", () => quietly(async () => {
  let broken = true;
  const Unstable = () => {
    if (broken) throw new Error("secret detail");
    return createElement("span", null, "Recovered");
  };
  const view = render(outlet(createSlot(slot([
    item({ id: "unstable", View: Unstable }), item({ id: "good", View: label("Good view") }),
  ]))));
  assert.match(output(view), /Good view/);
  assert.match(output(view), /Extension view failed: unstable/);
  assert.doesNotMatch(output(view), /secret detail/);
  broken = false;
  act(() => view.root.findByType("button").props.onClick());
  assert.match(output(view), /Recovered/);
  assert.equal(view.root.findAllByProps({ role: "alert" }).length, 0);
  act(() => view.unmount());
}));

test("lazy views load or fail without hiding other views", () => quietly(async () => {
  let finish;
  let fail;
  const Slow = lazy(() => new Promise((resolve) => { finish = resolve; }));
  const Missing = lazy(() => new Promise((_, reject) => { fail = reject; }));
  const view = render(outlet(createSlot(slot([
    item({ id: "slow", View: Slow }), item({ id: "missing", View: Missing }),
    item({ id: "good", View: label("Good view") }),
  ]))));
  assert.match(output(view), /Good view/);
  assert.equal(view.root.findAllByProps({ role: "status" }).length, 2);
  await act(async () => { finish({ default: label("Slow view") }); fail(new Error("secret detail")); });
  assert.match(output(view), /Slow view/);
  assert.match(output(view), /Good view/);
  assert.match(output(view), /Extension view failed: missing/);
  assert.doesNotMatch(output(view), /secret detail/);
  act(() => view.unmount());
}));

// CI gate: the running app quarantines these problems, so they must fail here.
test("bundled findings contributions pass strict registration", async () => {
  const root = new URL("../../src/modules/", import.meta.url);
  const files = readdirSync(root).sort()
    .map((name) => new URL(`${name}/findings.contribution.ts`, root)).filter((file) => existsSync(file));
  assert.ok(files.length > 0);
  const modules = await Promise.all(files.map((file) => import(file.href)));
  createSlot(slot(modules.map((module) => module.contribution), { name: "run.findings" }));
  // The host must read whole modules: a named glob import turns a missing export into a link error.
  const host = readFileSync(new URL("../features/extensions/UiModules.tsx", root), "utf8");
  assert.doesNotMatch(host, /import:\s*"contribution"/);
});
