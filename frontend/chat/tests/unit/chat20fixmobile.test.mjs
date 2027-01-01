// Run: node --import ./tests/unit/register-ts.mjs --test tests/unit/chat20fixmobile.test.mjs
//
// Leaving a live or local session on the phone loses neither the unsent message nor the reason a send failed, a fork
// never drops pictures silently, and an edited new chat is a request of its own.
import assert from "node:assert/strict";
import { test } from "node:test";
import { act, box, flush, icon, load, noop, render, text } from "./renderGuardHarness.mjs";

const lost = () => new TypeError("Failed to fetch");
function deferred() {
  const handle = {};
  handle.promise = new Promise((done, fail) => Object.assign(handle, { done, fail }));
  return handle;
}
const settle = async (run) => { await act(async () => { await run(); }); await flush(); };
const button = (view, label) => view.root.findAll((node) => node.type === "button"
  && (node.props["aria-label"] === label || text(node) === label))[0];
const press = (view, label = "Send") => settle(() => { button(view, label).props.onClick(); });
const field = (view) => view.root.findByType("textarea");
const type = (view, value) => act(() => field(view).props.onChange({ target: { value } }));
const alertText = (view) => view.root.findAllByProps({ role: "alert" }).map(text).join("");
const attached = (view) => view.root.findAllByProps({ alt: "Attached picture" }).length;
const attach = (view, name = "a.png") => settle(() =>
  view.root.findByProps({ type: "file" }).props.onChange({ target: { files: [{ name }] } }));
const close = (view) => act(() => view.unmount());
const FORK = "Fork with this message";

/** One phone app: session pages opened from it share what the app keeps between them. */
function phone({ sendLive = async () => ({}), forkLive = async () => ({ thread_id: "f1" }), takeOver = async () => ({ thread_id: "t1" }) } = {}) {
  const drafts = load("mobile/macSessionDraft.ts");
  const opened = [];
  const { LivePage } = load("mobile/LivePage.tsx", {
    macSessionDraft: drafts,
    mobileApi: { sendLive, forkLive, loadLiveMessages: async () => ({}), loadLiveProgress: async () => ({}) },
    mobileLiveSessions: { readLiveMessages: () => ({ items: [], running: true }) },
    mobileLiveProgress: { readLiveProgress: () => ({ events: [], status: "", running: true }), liveStatusText: () => "",
      mergeProgress: () => [], progressSteps: () => [], groupSteps: () => [] },
    liveTimeline: { loadOpen: () => new Set(), saveOpen: noop, buildLiveTimeline: () => [] },
    pictures: { MAX_PICTURES: 3, shrinkPicture: async () => "small" },
    pullToRefresh: { useRefreshEvent: noop }, useFollowBottom: { useFollowBottom: () => [false, noop] },
    mobileChatBrowser: { copy: noop, selecting: () => false }, LiveSteps: {}, liveMessageView: {}, icons: { Icon: icon },
    RunLine: { RunLineSubline: box("line") }, engineSeatModel: { runLine: () => "" },
  }, { window: { setInterval: () => 1, clearInterval: noop } });
  const { LocalSessionPage } = load("mobile/LocalSessionPage.tsx", {
    macSessionDraft: drafts, mobileApi: { takeOver }, mobileDeviceChats: { billingLabel: () => "" },
    mobileUsageModel: { shortTime: () => "" }, icons: { Icon: icon },
  });
  return {
    drafts, opened,
    live: (peer = "s1", deviceId = "d1") => render(LivePage, { session: { peer, deviceId, name: "S", fresh: true }, onBack: noop,
      onForked: (started) => opened.push(started.thread_id) }),
    local: (id = "s1") => render(LocalSessionPage, { session: { id, title: "L", online: true, takeoverAllowed: true },
      onBack: noop, onStarted: (threadId) => opened.push(threadId) }),
  };
}

test("an unsent live message and its pictures survive leaving, each in its own session", async () => {
  const app = phone();
  const first = await app.live();
  type(first, "Look at this");
  await attach(first);
  assert.equal(attached(first), 1);
  close(first);
  for (const open of [() => app.live("s2"), () => app.live("s1", "d2"), () => app.local("s1")]) {
    const other = await open();
    assert.equal(field(other).props.value, "");
    assert.equal(attached(other), 0);
    close(other);
  }
  const again = await app.live();
  assert.equal(field(again).props.value, "Look at this");
  assert.equal(attached(again), 1);
  close(again);
});

test("an unsent local session message survives leaving", async () => {
  const app = phone();
  const first = await app.local();
  type(first, "Continue");
  close(first);
  const again = await app.local();
  assert.equal(field(again).props.value, "Continue");
  close(again);
});

for (const kind of ["live", "local"]) {
  test(`a ${kind} send that fails after its page was left is shown there on return, with its text`, async () => {
    const answer = deferred();
    let calls = 0;
    const send = () => { calls += 1; return answer.promise; };
    const app = phone({ sendLive: send, takeOver: send });
    const first = await app[kind]();
    type(first, "Go");
    await press(first);
    close(first);
    const waiting = await app[kind]();
    assert.equal(button(waiting, "Send").props.disabled, true, "the send under way is not started twice");
    await press(waiting);
    assert.equal(calls, 1);
    close(waiting);
    await settle(() => answer.fail(lost()));
    const again = await app[kind]();
    assert.match(alertText(again), /may have gone through/);
    assert.equal(field(again).props.value, "Go");
    assert.equal(button(again, "Send").props.disabled, false);
    close(again);
  });

  test(`a ${kind} send that arrives after its page was left does not keep its text`, async () => {
    const answer = deferred();
    const app = phone({ sendLive: () => answer.promise, takeOver: () => answer.promise });
    const first = await app[kind]();
    type(first, "Go");
    await press(first);
    close(first);
    await settle(() => answer.done({ thread_id: "t1" }));
    const again = await app[kind]();
    assert.equal(field(again).props.value, "");
    assert.equal(alertText(again), "");
    assert.equal(field(again).props.readOnly, false);
    assert.deepEqual(app.opened, []);
    close(again);
  });
}

test("signing out forgets session drafts, also when a send fails afterwards", async () => {
  const answer = deferred();
  const app = phone({ sendLive: () => answer.promise });
  const live = await app.live();
  type(live, "Private words");
  await attach(live);
  await press(live);
  close(live);
  const local = await app.local();
  type(local, "More private words");
  close(local);
  const { clearMobileAppData } = load("mobile/mobileAppLoad.ts", { macSessionDraft: app.drafts }, { navigator: {} });
  clearMobileAppData(new Proxy({}, { get: () => noop }));
  await settle(() => answer.fail(lost()));
  for (const open of [app.live, app.local]) {
    const next = await open();
    assert.equal(field(next).props.value, "");
    assert.equal(attached(next), 0);
    assert.equal(alertText(next), "");
    close(next);
  }
});

test("a fork waits until attached pictures are removed and says why", async () => {
  const forks = [];
  const app = phone({ forkLive: async (...args) => { forks.push(args); return { thread_id: "f1" }; } });
  const view = await app.live();
  type(view, "Go on");
  await attach(view);
  assert.equal(button(view, FORK).props.disabled, true);
  assert.match(text(view.root), /cannot take pictures/);
  act(() => button(view, "Remove picture").props.onClick());
  assert.equal(button(view, FORK).props.disabled, false);
  assert.doesNotMatch(text(view.root), /cannot take pictures/);
  await press(view, FORK);
  assert.equal(JSON.stringify(forks), JSON.stringify([["d1", "s1", "Go on"]]));
  assert.deepEqual(app.opened, ["f1"]);
  close(view);
  const again = await app.live();
  assert.equal(field(again).props.value, "", "the message went to the copy");
  close(again);
});

test("a fork that fails after its page was left keeps the message and shows the reason", async () => {
  const answer = deferred();
  const app = phone({ forkLive: () => answer.promise });
  const first = await app.live();
  type(first, "Go on");
  await press(first, FORK);
  assert.equal(button(first, "Attach a picture").props.disabled, true, "a picture added now would not be in the copy");
  close(first);
  await settle(() => answer.fail(Object.assign(new Error("refused"), { status: 409, code: "session_busy" })));
  const again = await app.live();
  assert.match(alertText(again), /Fork it once it is idle/);
  assert.equal(field(again).props.value, "Go on");
  close(again);
});

// ---- new chat ------------------------------------------------------------------------------------

function newChat(send) {
  const drafts = load("mobile/newChatDraft.ts");
  const keys = [];
  const { startNewChat } = load("mobile/newChatStart.ts", {
    newChatDraft: drafts, mobileApi: { send: (body) => { keys.push(body.idempotency_key); return send(); } },
  });
  const draft = drafts.openNewChatDraft("p1", [{ id: "p1" }]);
  const write = (prompt) => drafts.writeNewChatPrompt(draft, prompt);
  const start = () => startNewChat({ draft, prompt: draft.prompt, busy: false, setBusy: noop, setError: noop, projectId: "p1",
    serverOptions: {}, turnOptions: {} }, { onServer: true, device: null, blocked: "" }, noop);
  return { keys, write, start };
}

test("a failed new chat edited to other words gets a new key; the same words keep theirs", async () => {
  const chat = newChat(async () => { throw lost(); });
  for (const words of ["Fix the build", "Fix the tests", "Fix the build", " Fix the build "]) {
    chat.write(words);
    await chat.start();
  }
  const [first, edited, back, padded] = chat.keys;
  assert.ok(first);
  assert.notEqual(edited, first);
  assert.deepEqual([back, padded], [first, first]);
});

test("a new chat emptied during a send that fails keeps the key for the same words", async () => {
  const answer = deferred();
  const chat = newChat(() => answer.promise);
  chat.write("Go");
  const starting = chat.start();
  chat.write("");
  answer.fail(lost());
  await starting;
  chat.write("Go");
  await chat.start();
  assert.equal(chat.keys[1], chat.keys[0]);
});
