// Run: node --import ./tests/unit/register-ts.mjs --test tests/unit/wsMobile.test.mjs
//
// Switching the Workspace on the phone: only one of the person's own Workspaces can be chosen, nothing of the
// previous one stays, and input that would be lost is only given up after a confirmation.
import assert from "node:assert/strict";
import { test } from "node:test";
import { createElement } from "react";
import { OFFLINE, settle, startApp } from "./mobileRoleHarness.mjs";
import { act, box, icon, load, noop, render, text } from "./renderGuardHarness.mjs";

const BOOTSTRAP = "/chat/api/bootstrap";
const WORKSPACES = [{ id: "p1", name: "Alpha", isDefault: true }, { id: "p2", name: "Beta" }];

test("an ID outside the person's Workspaces is neither chosen, stored nor asked for", async () => {
  const app = await startApp({ choice: "p1" });
  const stored = [];
  app.browser.window.localStorage.setItem = (key, value) => stored.push(value);
  await app.do(() => app.screen().switcher.props.onChange("p9"));
  assert.equal(app.screen().workspace, "p1");
  assert.equal(app.screen().openTasks, 1);
  assert.deepEqual(stored, []);
  assert.equal(app.platform.asked.some((url) => url.includes("p9")), false);
  await app.do(() => app.screen().switcher.props.onChange("p2"));
  assert.equal(app.screen().workspace, "p2");
  assert.deepEqual(stored, ["p2"]);
  app.close();
});

test("a switch drops the previous Workspace's counts and start-run sheet, also without a connection", async () => {
  const app = await startApp({ choice: "p1" });
  await app.do(() => app.screen().setStartingRun(true));
  assert.equal(app.screen().openTasks, 1);
  app.platform.answers[BOOTSTRAP] = OFFLINE;
  await app.do(() => app.screen().switcher.props.onChange("p2"));
  const shown = app.screen();
  assert.equal(shown.workspace, "p2");
  assert.equal(shown.startingRun, false);
  for (const key of ["openTasks", "myTasks", "runRows", "usage"]) assert.equal(shown[key], null, key);
  assert.match(shown.error, /VPN/);
  app.close();
});

test("choosing the current Workspace again keeps its lists and the open sheet", async () => {
  const app = await startApp({ choice: "p1" });
  await app.do(() => app.screen().setStartingRun(true));
  app.platform.answers[BOOTSTRAP] = OFFLINE;
  await app.do(() => app.screen().switcher.props.onChange("p1"));
  assert.equal(app.screen().openTasks, 1);
  assert.equal(app.screen().startingRun, true);
  app.close();
});

test("My role follows a switch in place, and a late answer for the previous Workspace is ignored", async () => {
  const app = await startApp({ choice: "p1" });
  let release;
  app.platform.held.set(BOOTSTRAP, new Promise((done) => { release = done; }));
  await app.do(() => app.browser.poll());
  await app.do(() => app.screen().openPage({ kind: "role" }));
  await app.do(() => app.detail().props.switcher.props.onChange("p2"));
  assert.equal(app.detail().kind, "RolePage");
  assert.equal(app.detail().props.workspaceId, "p2");
  await app.do(() => release());
  app.platform.answers[BOOTSTRAP] = OFFLINE;
  await app.do(() => app.detail().props.onBack());
  assert.equal(app.screen().workspace, "p2");
  assert.equal(app.screen().openTasks, null);
  app.close();
});

test("only a plugin page, which may hold unsent input, asks before a switch", async () => {
  const app = await startApp({ choice: "p1" });
  const key = app.screen().phonePages[0].key;
  assert.equal(app.screen().switcher.props.confirmText, undefined);
  await app.do(() => app.screen().openPage({ kind: "plugin", key }));
  assert.match(app.detail().props.switcher.props.confirmText, /not saved or sent/);
  await app.do(() => app.detail().props.onBack());
  await app.do(() => app.screen().openPage({ kind: "role" }));
  assert.equal(app.detail().props.switcher.props.confirmText, undefined);
  app.close();
});

async function openSwitcher(more = {}) {
  const { WorkspaceSwitcher } = load("mobile/WorkspaceSwitcher.tsx", {
    BottomSheet: { BottomSheet: box("sheet") }, icons: { Icon: icon },
  });
  const chosen = [];
  const props = { workspace: "p1", workspaces: WORKSPACES, onChange: (id) => chosen.push(id), confirmText: "Input is lost.", ...more };
  const view = await render(WorkspaceSwitcher, props);
  const press = (testid) => act(() => view.root.findByProps({ "data-testid": testid }).props.onClick());
  const options = () => view.root.findAll((node) => node.type === "button" && node.props.role === "option");
  press("m-workspace-chip");
  return {
    view, chosen, press, options,
    choose: (index) => act(() => options()[index].props.onClick()),
    open: () => view.root.findAllByProps({ "data-testid": "sheet" }).length > 0,
    update: (next) => act(() => view.update(createElement(WorkspaceSwitcher, { ...props, ...next }))),
  };
}

test("the switch waits for the confirmation; staying keeps the Workspace", async () => {
  const sheet = await openSwitcher();
  sheet.choose(2);
  assert.deepEqual(sheet.chosen, []);
  assert.match(text(sheet.view.root), /Input is lost\./);
  sheet.press("m-workspace-stay");
  assert.deepEqual(sheet.chosen, []);
  assert.equal(sheet.open(), false);
  sheet.press("m-workspace-chip");
  sheet.choose(2);
  sheet.press("m-workspace-confirm");
  assert.deepEqual(sheet.chosen, ["p2"]);
  assert.equal(sheet.open(), false);
  act(() => sheet.view.unmount());
});

test("no confirmation when the page keeps its Workspace, or without anything to lose", async () => {
  const same = await openSwitcher();
  same.choose(0); // All workspaces: the page stays on the default one
  assert.deepEqual(same.chosen, [""]);
  act(() => same.view.unmount());
  const plain = await openSwitcher({ confirmText: undefined });
  plain.choose(2);
  assert.deepEqual(plain.chosen, ["p2"]);
  act(() => plain.view.unmount());
});

test("a Workspace taken away during the confirmation can no longer be confirmed", async () => {
  const sheet = await openSwitcher();
  sheet.choose(2);
  sheet.update({ workspaces: [WORKSPACES[0]] });
  assert.equal(sheet.view.root.findAllByProps({ "data-testid": "m-workspace-confirm" }).length, 0);
  assert.equal(sheet.options().length, 2);
  act(() => sheet.view.unmount());
});

async function newChat({ devices, loadPolicy }) {
  const seen = {};
  const { NewChatSheet } = load("mobile/NewChatSheet.tsx", {
    mobileApi: { loadDevices: async () => ({ items: devices }), loadPolicy, send: noop },
    ServerOptionsBar: { ServerOptionsBar: (props) => { seen.server = props; return null; } },
    TurnOptionsBar: { TurnOptionsBar: box("turn-options") },
    useTurnOptions: { useTurnOptions: () => [{ model: "", permissionMode: "default", effort: "" }, noop] },
    icons: { Icon: icon },
  });
  const view = await render(NewChatSheet, { projects: WORKSPACES, initialProjectId: "p1", onClose: noop, onStarted: noop });
  await settle();
  const change = (id, value) => act(async () => view.root.findByProps({ id }).props.onChange({ target: { value } }));
  return { view, seen, change };
}

test("a new chat keeps its message on a switch, but not the previous Workspace's Server model", async () => {
  const { view, seen, change } = await newChat({ devices: [], loadPolicy: async (id) => ({ project_id: id, enabled: true }) });
  await change("m-prompt", "Unsent words");
  await act(async () => seen.server.onChange({ runtimeTargetId: "alpha-model", thinkingLevel: "deep" }));
  assert.equal(seen.server.options.runtimeTargetId, "alpha-model");
  await change("m-workspace", "p2");
  assert.equal(seen.server.projectId, "p2");
  assert.equal(seen.server.options.runtimeTargetId, "");
  assert.equal(seen.server.options.thinkingLevel, "deep");
  assert.equal(view.root.findByProps({ id: "m-prompt" }).props.value, "Unsent words");
  act(() => view.unmount());
});

test("a late device policy of the previous Workspace does not unblock a new chat", async () => {
  const waiting = {};
  const { view, change } = await newChat({
    devices: [{ id: "d1", name: "Laptop", connected: true, folders: ["/work/app"] }],
    loadPolicy: (id) => new Promise((done) => { waiting[id] = done; }),
  });
  await change("m-workspace", "p2");
  await act(async () => waiting.p2({ project_id: "p2", enabled: false }));
  assert.match(text(view.root), /does not run chats on Macs/);
  await act(async () => waiting.p1({ project_id: "p1", enabled: true }));
  assert.match(text(view.root), /does not run chats on Macs/);
  act(() => view.unmount());
});
