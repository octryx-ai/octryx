// Run: node --import ./tests/unit/register-ts.mjs --test tests/unit/wsPhone.test.mjs
//
// Starting a chat on the phone: a retry never starts a second one, a failed Mac list leaves the Server usable, a Mac
// chat waits for its Workspace's policy, and closing the sheet keeps the message.
import assert from "node:assert/strict";
import { test } from "node:test";
import { createElement } from "react";
import TestRenderer from "react-test-renderer";
import { settle } from "./mobileRoleHarness.mjs";
import { act, box, icon, load, noop, text } from "./renderGuardHarness.mjs";

const WORKSPACES = [{ id: "p1", name: "Alpha" }, { id: "p2", name: "Beta" }];
const LAPTOP = { id: "d1", name: "Laptop", connected: true, folders: ["/work/app"], profiles: ["governed"] };
const allowed = (id) => ({ project_id: id, enabled: true, allowed_profiles: ["governed"] });
const STARTED = { selectedSession: { id: "s1" } };

function page() {
  const keys = new Set();
  const document = {
    hidden: false, activeElement: null,
    addEventListener: (name, fn) => { if (name === "keydown") keys.add(fn); },
    removeEventListener: (_name, fn) => keys.delete(fn),
  };
  const element = (name, more = {}) => {
    const node = { name, isConnected: true, focus: () => { document.activeElement = node; }, ...more };
    return node;
  };
  const items = ["close", "message"].map((name) => element(name));
  const panel = element("panel", { querySelectorAll: () => items });
  const press = (key, shiftKey = false) => act(() => [...keys].forEach((fn) => fn({ key, shiftKey, preventDefault: noop })));
  return { document, element, items, panel, press, focused: () => document.activeElement?.name, listening: () => keys.size };
}

/** One phone app: sheets opened from it share what the app keeps between them. */
function phone({ devices = async () => ({ items: [] }), policy = async (id) => allowed(id), send = async () => STARTED } = {}) {
  const dom = page();
  const draft = load("mobile/newChatDraft.ts");
  const bodies = [];
  const started = [];
  const { NewChatSheet } = load("mobile/NewChatSheet.tsx", {
    newChatDraft: draft,
    mobileApi: { loadDevices: devices, loadPolicy: policy, send: (body) => { bodies.push(body); return send(bodies.length); } },
    ServerOptionsBar: { ServerOptionsBar: box("server-options") },
    TurnOptionsBar: { TurnOptionsBar: box("turn-options") },
    useTurnOptions: { useTurnOptions: () => [{ model: "", permissionMode: "", effort: "" }, noop] },
    icons: { Icon: icon },
  }, { document: dom.document });
  const open = async (more = {}) => {
    let view;
    const closed = [];
    const props = { projects: WORKSPACES, initialProjectId: "p1", workspacesState: "ready", onClose: () => closed.push(1),
      onStarted: (id) => started.push(id), ...more };
    await act(async () => { view = TestRenderer.create(createElement(NewChatSheet, props), { createNodeMock: () => dom.panel }); });
    await settle();
    const button = (label) => view.root.findAll((node) => node.type === "button" && label.test(text(node)))[0];
    const start = () => button(/^Start on/);
    const click = async (node) => { await act(async () => { node.props.onClick(); }); await settle(); };
    return {
      closed, button, start, click,
      shown: () => text(view.root),
      value: (id) => view.root.findByProps({ id }).props.value,
      change: async (id, value) => {
        await act(async () => view.root.findByProps({ id }).props.onChange({ target: { value } }));
        await settle();
      },
      update: async (next) => {
        await act(async () => view.update(createElement(NewChatSheet, { ...props, ...next })));
        await settle();
      },
      close: () => act(() => view.unmount()),
    };
  };
  return { dom, draft, bodies, started, open };
}

const lostOnce = async (attempt) => {
  if (attempt === 1) throw new TypeError("Failed to fetch");
  return STARTED;
};
const keysOf = (app) => app.bodies.map((body) => body.idempotency_key);

test("a retry after a lost answer keeps its key; the next chat gets a new one", async () => {
  const app = phone({ send: lostOnce });
  const sheet = await app.open();
  await sheet.change("m-prompt", "Fix the build");
  await sheet.click(sheet.start());
  assert.match(sheet.shown(), /The chat did not start/);
  await sheet.click(sheet.start());
  assert.deepEqual(app.started, ["s1"]);
  sheet.close();
  const next = await app.open();
  assert.equal(next.value("m-prompt"), "");
  await next.change("m-prompt", "Fix the build");
  await next.click(next.start());
  const [first, retry, other] = keysOf(app);
  assert.ok(first);
  assert.equal(retry, first);
  assert.notEqual(other, first);
  next.close();
});

test("the retry keeps its key when the sheet was closed in between", async () => {
  const app = phone({ send: lostOnce });
  const sheet = await app.open();
  await sheet.change("m-workspace", "p2");
  await sheet.change("m-prompt", "Fix the build");
  await sheet.click(sheet.start());
  sheet.close();
  const again = await app.open();
  assert.equal(again.value("m-prompt"), "Fix the build");
  assert.equal(again.value("m-workspace"), "p2");
  await again.click(again.start());
  assert.equal(keysOf(app)[1], keysOf(app)[0]);
  again.close();
});

test("another Workspace or a message written anew does not reuse the key", async () => {
  const app = phone({ send: async () => { throw new Error("down"); } });
  const sheet = await app.open();
  await sheet.change("m-prompt", "First");
  await sheet.click(sheet.start());
  await sheet.change("m-workspace", "p2");
  await sheet.click(sheet.start());
  await sheet.change("m-prompt", "");
  await sheet.change("m-prompt", "Second");
  await sheet.click(sheet.start());
  assert.equal(new Set(keysOf(app)).size, 3);
  sheet.close();
});

test("two taps send once, and a sheet reopened during the send does not send again", async () => {
  let answer;
  const app = phone({ send: () => new Promise((done) => { answer = done; }) });
  const sheet = await app.open();
  await sheet.change("m-prompt", "Go");
  const tap = sheet.start().props.onClick;
  await act(async () => { tap(); tap(); });
  assert.equal(app.bodies.length, 1);
  sheet.close();
  const again = await app.open();
  await again.click(again.start());
  assert.equal(app.bodies.length, 1);
  assert.match(again.shown(), /still being sent/);
  await act(async () => answer(STARTED));
  assert.deepEqual(app.started, [], "a closed sheet does not open its chat over another page");
  again.close();
});

test("without the Mac list the Server can be used and the list loaded again", async () => {
  let attempts = 0;
  const app = phone({ devices: async () => {
    attempts += 1;
    if (attempts === 1) throw new Error("down");
    return { items: [LAPTOP] };
  } });
  const sheet = await app.open();
  assert.match(sheet.shown(), /Your Macs could not be loaded/);
  assert.equal(sheet.value("m-device"), "server");
  await sheet.change("m-prompt", "Go");
  assert.equal(sheet.start().props.disabled, false);
  await sheet.click(sheet.button(/^Try again$/));
  assert.doesNotMatch(sheet.shown(), /could not be loaded/);
  assert.match(sheet.shown(), /Laptop/);
  assert.equal(sheet.value("m-device"), "server", "the retry does not move the chat to a Mac");
  await sheet.click(sheet.start());
  assert.equal(app.bodies[0].execution_target, undefined);
  sheet.close();
});

test("a Mac chat waits for the policy of its own Workspace", async () => {
  const waiting = {};
  const app = phone({
    devices: async () => ({ items: [LAPTOP] }),
    policy: (id) => new Promise((done, fail) => { waiting[id] = { done, fail }; }),
  });
  const sheet = await app.open();
  const answer = async (id, how, value) => { await act(async () => waiting[id][how](value)); await settle(); };
  await sheet.change("m-prompt", "Go");
  assert.equal(sheet.start().props.disabled, true, "loading");
  await answer("p1", "done", allowed("p1"));
  assert.equal(sheet.start().props.disabled, false, "ready");
  await sheet.change("m-workspace", "p2");
  assert.equal(sheet.start().props.disabled, true, "loading again after a switch");
  await answer("p2", "fail", new Error("down"));
  assert.equal(sheet.start().props.disabled, true, "failed");
  assert.match(sheet.shown(), /could not be loaded/);
  await sheet.click(sheet.button(/^Try again$/));
  await answer("p2", "done", allowed("p2"));
  assert.equal(sheet.start().props.disabled, false, "ready after the retry");
  sheet.close();
});

test("a failed policy does not hold back a chat on the Server", async () => {
  const app = phone({ devices: async () => ({ items: [LAPTOP] }), policy: async () => { throw new Error("down"); } });
  const sheet = await app.open();
  await sheet.change("m-prompt", "Go");
  assert.equal(sheet.start().props.disabled, true);
  await sheet.change("m-device", "server");
  assert.equal(sheet.start().props.disabled, false);
  sheet.close();
});

test("closing keeps the message until the person signs out", async () => {
  const app = phone();
  const sheet = await app.open();
  await sheet.change("m-prompt", "Unsent words");
  sheet.close();
  const again = await app.open();
  assert.equal(again.value("m-prompt"), "Unsent words");
  again.close();
  const { clearMobileAppData } = load("mobile/mobileAppLoad.ts", { newChatDraft: app.draft }, { navigator: {} });
  clearMobileAppData(new Proxy({}, { get: () => noop }));
  const next = await app.open();
  assert.equal(next.value("m-prompt"), "");
  next.close();
});

test("the sheet takes focus, keeps Tab inside, closes on Escape and gives focus back", async () => {
  const app = phone();
  app.dom.element("opener").focus();
  const sheet = await app.open();
  assert.equal(app.dom.focused(), "panel");
  app.dom.press("Tab", true);
  assert.equal(app.dom.focused(), "message");
  app.dom.press("Tab");
  assert.equal(app.dom.focused(), "close");
  app.dom.press("Escape");
  assert.equal(sheet.closed.length, 1);
  sheet.close();
  assert.equal(app.dom.focused(), "opener");
  assert.equal(app.dom.listening(), 0);
});

const UNLOADED = { projects: [], initialProjectId: "", workspacesState: "loading" };
const LOADED = { projects: WORKSPACES, initialProjectId: "p2", workspacesState: "ready" };

for (const [place, devices] of [["the Server", []], ["a Mac", [LAPTOP]]]) {
  test(`a sheet opened before the Workspaces loaded takes the chosen one for ${place}`, async () => {
    const app = phone({ devices: async () => ({ items: devices }) });
    const sheet = await app.open(UNLOADED);
    await sheet.change("m-prompt", "Plan the week");
    assert.match(sheet.shown(), /Loading your Workspaces/);
    assert.equal(sheet.start().props.disabled, true);
    await sheet.click(sheet.start());
    assert.equal(app.bodies.length, 0, "never sent without a Workspace");
    await sheet.update(LOADED);
    assert.equal(sheet.value("m-workspace"), "p2");
    assert.equal(sheet.value("m-prompt"), "Plan the week");
    await sheet.click(sheet.start());
    assert.equal(app.bodies[0].project_id, "p2");
    sheet.close();
  });
}

test("a message written before the Workspaces loaded survives closing the sheet", async () => {
  const app = phone();
  const sheet = await app.open(UNLOADED);
  await sheet.change("m-prompt", "Plan the week");
  sheet.close();
  const again = await app.open(LOADED);
  assert.equal(again.value("m-prompt"), "Plan the week");
  assert.equal(again.value("m-workspace"), "p2");
  again.close();
});

test("a later change of the phone's Workspace does not move a chat that has one", async () => {
  const app = phone();
  const sheet = await app.open();
  await sheet.update(LOADED);
  assert.equal(sheet.value("m-workspace"), "p1");
  sheet.close();
});

test("Workspaces that failed to load block the start; a person without any can still start on the Server", async () => {
  const app = phone();
  const sheet = await app.open({ ...UNLOADED, workspacesState: "failed" });
  await sheet.change("m-prompt", "Go");
  assert.match(sheet.shown(), /Your Workspaces could not be loaded/);
  assert.equal(sheet.start().props.disabled, true);
  await sheet.update({ ...UNLOADED, workspacesState: "ready" });
  assert.equal(sheet.start().props.disabled, false);
  sheet.close();
  const { workspacesLoadState } = load("mobile/mobileWorkspace.ts");
  assert.equal(workspacesLoadState([], true, ""), "loading");
  assert.equal(workspacesLoadState([], false, "down"), "failed");
  assert.equal(workspacesLoadState([], false, ""), "ready");
  assert.equal(workspacesLoadState(WORKSPACES, true, "down"), "ready");
});

test("losing access never transfers a saved message to another workspace", async () => {
  const { openNewChatDraft, writeNewChatPrompt } = await import("../../src/mobile/newChatDraft.ts");
  const first = openNewChatDraft("a", [{ id: "a" }]);
  writeNewChatPrompt(first, "Keep this in the first workspace");
  const second = openNewChatDraft("b", [{ id: "b" }]);
  assert.equal(second.projectId, "b");
  assert.equal(second.prompt, "");
});
