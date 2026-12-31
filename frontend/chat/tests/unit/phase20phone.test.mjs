// The standalone phone app: runs, approvals and operations stay usable on return, on a failed load and when access
// or the decision is gone; the smaller pages say in words what a person can do next.
import assert from "node:assert/strict";
import { test } from "node:test";
import { createElement } from "react";
import { startApp } from "./mobileRoleHarness.mjs";
import { act, box, flush, icon, load, noop, render, text } from "./renderGuardHarness.mjs";

const buttons = (root) => root.findAll((node) => node.type === "button");
const button = (root, label) => buttons(root).find((node) => text(node) === label);
const alerts = (root) => root.findAll((node) => typeof node.type === "string" && node.props.role === "alert").map(text);
const byId = (root, id) => root.findAll((node) => typeof node.type === "string" && node.props["data-testid"] === id);
const tap = async (node) => { await act(async () => { await node.props.onClick(); }); await flush(); };
const close = (view) => act(() => view.unmount());
const before = (root, first, second) => {
  const all = text(root);
  assert.ok(all.includes(first) && all.includes(second), `${first} and ${second} both show`);
  assert.ok(all.indexOf(first) < all.indexOf(second), `${first} stands before ${second}`);
};
const failure = (status) => Object.assign(new Error("failed"), { status, code: null });
const timers = { setInterval: () => 1, clearInterval: noop, setTimeout, clearTimeout, scrollTo: noop };
const common = {
  icons: { Icon: icon }, pullToRefresh: { useRefreshEvent: noop, REFRESH_EVENT: "refresh" },
  StatusLabel: { StatusLabel: (p) => createElement("em", { "data-testid": p.testId }, p.label) },
};
const phone = (file, stubs = {}, globals = {}) =>
  load(`mobile/${file}`, { ...common, ...stubs }, { window: timers, ...globals });

// ---- runs --------------------------------------------------------------------------------------------------------

const RUNS = { runs: [
  { id: "r1", title: "Going run", status: "running" }, { id: "r2", title: "Waiting run", status: "waiting" },
  { id: "r3", title: "Old run", status: "completed" },
] };
const runsProps = { workspace: "p1", switcher: null, onOpen: noop, onStart: noop };

test("Runs: a waiting run stands above running ones and the chosen filter is still chosen on return", async () => {
  const { RunsPage } = phone("RunsPage.tsx", { mobileApi: { loadRuns: async () => RUNS } });
  const first = await render(RunsPage, runsProps);
  await tap(buttons(first.root).find((node) => text(node).startsWith("All")));
  before(first.root, "Waiting run", "Going run");
  close(first);
  const again = await render(RunsPage, runsProps);
  const chosen = buttons(again.root).filter((node) => node.props["aria-pressed"] === true).map(text);
  assert.deepEqual(chosen, ["All3"]);
  close(again);
  const other = await render(RunsPage, { ...runsProps, workspace: "p2" });
  assert.deepEqual(buttons(other.root).filter((node) => node.props["aria-pressed"] === true).map(text), ["Needs you1"]);
  close(other);
});

test("Runs: a failed load can be tried again; a refusal offers no pointless retry", async () => {
  let fail = failure(503);
  const { RunsPage } = phone("RunsPage.tsx", { mobileApi: { loadRuns: async () => { if (fail) throw fail; return RUNS; } } });
  const view = await render(RunsPage, runsProps);
  assert.deepEqual(alerts(view.root), ["The runs could not be loaded."]);
  fail = null;
  await tap(button(view.root, "Try again"));
  assert.deepEqual(alerts(view.root), []);
  assert.match(text(view.root), /Waiting run/);
  close(view);
  fail = failure(403);
  const refused = await render(RunsPage, runsProps);
  assert.deepEqual(alerts(refused.root), ["Your role does not show workflow runs."]);
  assert.equal(button(refused.root, "Try again"), undefined);
  close(refused);
});

test("Run: the open decision comes right after the state, and a failed load keeps the name and reloads", async () => {
  let fail = failure(503);
  const run = { id: "r1", title: "Add login", status: "waiting", branch: "feat/login", waiting: { question: "Ship it?" } };
  const { RunPage } = phone("RunPage.tsx", {
    mobileApi: { loadRun: async () => { if (fail) throw fail; return { run }; } },
    SpecStudioLink: { SpecStudioLink: () => "Studio" }, OpenFindings: { OpenFindings: () => "Findings" },
    RunActions: { RunActions: box("actions") }, RunPayload: { RunPayload: box("payload") }, RunTokens: { RunTokens: box("tokens") },
  });
  const view = await render(RunPage, { runId: "r1", title: "Add login", onBack: noop, links: {} });
  assert.equal(text(view.root.findByType("strong")), "Add login");
  assert.deepEqual(alerts(view.root), ["The run could not be loaded."]);
  fail = null;
  await tap(button(view.root, "Try again"));
  for (const later of ["Findings", "Studio", "feat/login"]) before(view.root, "Ship it?", later);
  close(view);
});

// ---- approvals ---------------------------------------------------------------------------------------------------

const APPROVAL = {
  id: "a1", action: "run", sessionId: "s1", workflowRunId: "r1", workspaceId: "w", requestedBy: "u", requestedByName: "Anna",
  createdAt: null, payload: { summary: "Run it" }, preview: "generic", title: "Run a command", subtitle: "", details: null,
  governance: false, decisions: [{ kind: "reject", label: "Deny" }, { kind: "approve", label: "Allow once" }],
};

async function openApproval(answer) {
  const listeners = {};
  const settled = [];
  const { ApprovalPage } = phone("ApprovalPage.tsx", {
    mobileApi: { decideApproval: async () => {}, loadDecidableApprovals: async () => answer() },
    ApprovalPreview: { PhonePreview: box("preview") }, RedactedText: { RedactedText: (p) => p.value },
  }, { document: { hidden: false, addEventListener: (name, fn) => { listeners[name] = fn; }, removeEventListener: noop } });
  const view = await render(ApprovalPage, { approval: APPROVAL, workspace: "Demo", onBack: noop, onSettled: () => settled.push(1),
    onOpenRun: noop, onOpenChat: noop });
  return { root: view.root, settled, resume: async () => { await act(async () => listeners.visibilitychange()); await flush(); },
    close: () => close(view) };
}
const WAITING = { items: [{ id: "a1", status: "pending", session_id: "s1", payload: {} }] };

test("Approval: decided elsewhere, it is no longer waiting: no decision button, the way to the run stays", async () => {
  let answer = WAITING;
  const page = await openApproval(() => answer);
  assert.equal(byId(page.root, "m-approval-approve").length, 1);
  answer = { items: [] };
  await page.resume();
  assert.equal(text(byId(page.root, "m-approval-status")[0]), "No longer waiting");
  assert.equal(byId(page.root, "m-approval-approve").length + byId(page.root, "m-approval-reject").length, 0);
  assert.equal(text(byId(page.root, "m-approval-link")[0]), "Open the run");
  assert.equal(page.settled.length, 1, "the open list is read again");
  page.close();
});

test("Approval: an unreachable platform or an unreadable answer never takes the decision away", async () => {
  for (const answer of [() => { throw failure(503); }, () => null, () => ({})]) {
    const page = await openApproval(answer);
    assert.equal(byId(page.root, "m-approval-approve").length, 1);
    assert.equal(page.settled.length, 0);
    page.close();
  }
});

// ---- operations --------------------------------------------------------------------------------------------------

test("Operations: a failed refresh keeps the last state and can be tried again; without a Workspace one can be chosen", async () => {
  const reloads = [];
  const state = { error: "The request failed (503).", loadedAt: 1, now: 2, reload: () => reloads.push(1),
    live: { counts: {}, runs: [{ id: "r1", title: "Stuck run", state: "needs_you", idleSeconds: null }], devices: [], seats: [] } };
  const { OperationsPage } = phone("OperationsPage.tsx", {
    useOperationsLive: { useOperationsLive: () => state, updatedText: () => "Updated 2 min ago" },
    operationsWords: { countTiles: () => [], runStateLabel: () => ({ label: "Needs you", tone: "attention", title: "" }), runMeta: () => "" },
    operationsActions: { cardLine: () => "", runMainAction: () => ({ label: "Answer" }) }, mobileSession: { startSession: noop },
  });
  const props = { workspace: "", switcher: createElement("i", null, "Switch"), onBack: noop, onOpenRun: noop };
  const view = await render(OperationsPage, props);
  assert.match(text(view.root), /Updated 2 min ago[\s\S]*Stuck run/);
  await tap(button(view.root, "Try again"));
  assert.equal(reloads.length, 1);
  close(view);
  Object.assign(state, { live: null, error: "Choose a Workspace to see what runs in it." });
  const empty = await render(OperationsPage, props);
  assert.match(text(empty.root), /Switch/);
  assert.equal(button(empty.root, "Try again"), undefined);
  close(empty);
});

// ---- return and scroll -------------------------------------------------------------------------------------------

test("a detail opens at its top and Back returns to the place in the list", async () => {
  const app = await startApp();
  const { window } = app.browser;
  window.scrollTo = (_left, top) => { window.scrollY = top; };
  window.scrollY = 640;
  await app.do(() => app.screen().openPage({ kind: "run", runId: "r1", title: "Run" }));
  assert.equal(window.scrollY, 0);
  await app.do(() => app.detail().props.onBack());
  assert.equal(window.scrollY, 640);
  app.close();
});

test("Chats: the search survives a visit to a chat, Clear search ends it, and signing out forgets it", async () => {
  const memory = load("mobile/pageViewMemory.ts");
  const { ChatsPage } = phone("ChatsPage.tsx", { pageViewMemory: memory, ChatList: { ChatRows: box("rows"), LiveRows: noop, LocalRows: noop } });
  const props = { switcher: null, threads: [{ id: "t", title: "Alpha" }], sessions: [], liveSessions: [], localSessions: [], loading: false, onNewChat: noop };
  const field = (view) => view.root.findByType("input");
  const first = await render(ChatsPage, props);
  await act(async () => field(first).props.onChange({ target: { value: "zzz" } }));
  close(first);
  const again = await render(ChatsPage, props);
  assert.equal(field(again).props.value, "zzz");
  assert.match(text(again.root), /No chat matches “zzz”\./);
  await tap(button(again.root, "Clear search"));
  assert.equal(field(again).props.value, "");
  await act(async () => field(again).props.onChange({ target: { value: "private" } }));
  close(again);
  load("mobile/mobileAppLoad.ts", { pageViewMemory: memory }, { navigator: {} }).clearMobileAppData(new Proxy({}, { get: () => noop }));
  const next = await render(ChatsPage, props);
  assert.equal(field(next).props.value, "");
  close(next);
});

test("Work items: whose, state and search are kept on return and sent together", async () => {
  const asked = [];
  const { TasksPage } = phone("TasksPage.tsx", {
    mobileApi: { loadCaseRuns: async () => ({}), loadTasks: async (query) => { asked.push(query); return { total: 1, state_counts: { review: 1 }, items: [] }; } },
    EpicCards: { EpicCards: () => null },
  });
  const props = { workspaces: {}, workspace: "p1", switcher: null, onOpen: noop };
  const first = await render(TasksPage, props);
  await act(async () => first.root.findByType("input").props.onChange({ target: { value: "KEY" } }));
  await tap(button(first.root, "Assigned to me"));
  await tap(button(first.root, "Review 1"));
  close(first);
  asked.length = 0;
  const again = await render(TasksPage, props);
  assert.equal(JSON.stringify(asked), JSON.stringify([{ mine: true, state: "review", q: "KEY", offset: 0, project: "p1" }]));
  close(again);
});

// ---- the smaller pages -------------------------------------------------------------------------------------------

test("Work item: the change plan stands before the description, and a failed plan is not called missing", async () => {
  let fail = failure(503);
  const { CasePage } = phone("CasePage.tsx", {
    mobileApi: { loadRun: async () => ({}), loadTask: async () => ({ id: "i1", description: "Long text" }),
      loadTaskPlans: async () => { if (fail) throw fail; return { items: [{ status: "draft", open_questions: ["Which branch?"] }] }; } },
    RunStart: { RunStart: box("run-start") },
  });
  const item = { id: "i1", key: "K-1", title: "Login", state: "ready", priority: "", source: "", url: "", run: null };
  const view = await render(CasePage, { item, workspace: "WS", onBack: noop, onOpenRun: noop });
  assert.doesNotMatch(text(view.root), /No change plan yet/);
  assert.equal(byId(view.root, "run-start").length, 1);
  fail = null;
  await tap(button(view.root, "Try again"));
  before(view.root, "Which branch?", "Long text");
  close(view);
});

test("Pool: a failed load is not called empty, and what the person can run comes first", async () => {
  let fail = failure(503);
  const entry = (id, title, can) => ({ id, session_id: `s-${id}`, title, needs: {}, can_run_now: can });
  const { PoolPage } = phone("PoolPage.tsx", { mobileSession: { api: async () => {
    if (fail) throw fail;
    return { entries: [entry("1", "Blocked work", false), entry("2", "Ready work", true)] };
  } } });
  const view = await render(PoolPage, { onBack: noop, onOpenChat: noop });
  assert.doesNotMatch(text(view.root), /No session waits/);
  fail = null;
  await tap(button(view.root, "Try again"));
  before(view.root, "Ready work", "Blocked work");
  close(view);
});

test("Devices: a Mac that needs something comes first; without a Mac the command can be copied and checked again", async () => {
  const copied = [];
  let items = [{ id: "1", name: "Fine", connected: true }, { id: "2", name: "Locked", connected: false, needs_login: true }];
  const { DevicesPage } = phone("DevicesPage.tsx", { mobileApi: { loadDevices: async () => ({ items }) }, ChatList: { LiveRows: noop } },
    { navigator: { clipboard: { writeText: async (value) => { copied.push(value); } } } });
  const view = await render(DevicesPage, { liveSessions: [], onBack: noop, onOpenLive: noop });
  before(view.root, "Locked", "Fine");
  close(view);
  items = [];
  const empty = await render(DevicesPage, { liveSessions: [], onBack: noop, onOpenLive: noop });
  await tap(button(empty.root, "Copy command"));
  assert.match(copied[0], /octryx-claude device enable/);
  assert.ok(button(empty.root, "Copied") && button(empty.root, "Check again"));
  close(empty);
});

test("More: signing out asks first", async () => {
  const out = [];
  const { MorePage } = phone("MorePage.tsx", { PushSettings: { PushSettings: () => null }, BottomSheet: { BottomSheet: box("sheet") } });
  const session = { user: { name: "Ann" }, device: { name: "Phone", login_expires_at: "2027-01-01T00:00:00Z" } };
  const view = await render(MorePage, { session, links: [], onSignOut: () => out.push(1) });
  await tap(button(view.root, "Sign out this phone"));
  assert.equal(out.length, 0);
  await tap(button(view.root, "Stay signed in"));
  assert.equal(byId(view.root, "sheet").length, 0);
  await tap(button(view.root, "Sign out this phone"));
  await tap(button(view.root, "Sign out"));
  assert.equal(out.length, 1);
  close(view);
});

test("Connect: a wrong code stays for correction and its error belongs to the field", async () => {
  const { ConnectPage } = phone("ConnectPage.tsx", { OctryxMark: { OctryxMark: noop } });
  const view = await render(ConnectPage, { onClaim: async () => { throw failure(404); } });
  await act(async () => view.root.findByType("input").props.onChange({ target: { value: "ABCD2345" } }));
  await act(async () => view.root.findByType("form").props.onSubmit({ preventDefault: noop }));
  const field = view.root.findByType("input").props;
  assert.equal(field.value, "ABCD-2345");
  assert.equal(field["aria-invalid"], true);
  assert.equal(view.root.findByProps({ id: field["aria-describedby"] }).props.role, "alert");
  close(view);
});

test("a terminal session and an offline Mac say where to answer and why Send is off", async () => {
  const { TerminalPage } = phone("TerminalPage.tsx", { RunLine: { RunLineSubline: noop }, engineSeatModel: { runLine: noop } });
  const terminal = await render(TerminalPage, { session: { title: "T", activity: "idle", lastText: "" }, onBack: noop });
  assert.match(text(terminal.root), /No answer yet[\s\S]*Answer it in the terminal/);
  assert.equal(terminal.root.findAll((node) => node.type === "textarea").length, 0);
  close(terminal);
  const { LocalSessionPage } = phone("LocalSessionPage.tsx", { mobileApi: {} });
  const session = { id: "l1", title: "L", deviceName: "Mac", folderName: "app", folder: "/app", profile: "x", online: false, takeoverAllowed: true };
  const local = await render(LocalSessionPage, { session, onBack: noop, onStarted: noop });
  const note = local.root.findByType("textarea").props["aria-describedby"];
  assert.match(text(local.root.findByProps({ id: note })), /offline/);
  close(local);
});
