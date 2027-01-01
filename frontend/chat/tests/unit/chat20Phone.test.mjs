// Run: node --import ./tests/unit/register-ts.mjs --test tests/unit/chat20Phone.test.mjs
//
// A phone reply sent again after a lost answer is the same request, and an answer that arrives late touches neither
// newer input (text, pictures) nor the page the person is on by then.
import assert from "node:assert/strict";
import { test } from "node:test";
import { act, box, flush, icon, load, noop, render, text } from "./renderGuardHarness.mjs";

const lost = () => new TypeError("Failed to fetch");
const refused = (status, code = null) => Object.assign(new Error("refused"), { status, code });
function deferred() {
  const handle = {};
  handle.promise = new Promise((done, fail) => Object.assign(handle, { done, fail }));
  return handle;
}
const settle = async (run) => { await act(async () => { await run(); }); await flush(); };
const button = (view, label) => view.root.findAll((node) => node.type === "button"
  && (node.props["aria-label"] === label || text(node) === label))[0];
const field = (view) => view.root.findByType("textarea");
const type = (view, value) => act(() => field(view).props.onChange({ target: { value } }));
const alertText = (view) => view.root.findAllByProps({ role: "alert" }).map(text).join("");

/** One phone app: chats opened from it share what the app keeps between them. */
function phone({ send = async () => ({}), takeOver = async () => ({}), loadMessages = async () => ({ messages: [] }), timers } = {}) {
  const bodies = [];
  const replyDraft = load("mobile/replyDraft.ts");
  const { ChatPage } = load("mobile/ChatPage.tsx", {
    replyDraft,
    mobileApi: {
      send: (body) => { bodies.push(body); return send(bodies.length); }, takeOver, loadMessages,
      loadJobs: async () => ({ items: [] }), loadSessionView: async () => null, stopJob: async () => {},
    },
    // With `timers` the real polling runs and each wait is collected there instead of passing.
    ...(timers ? {} : { useChatPolling: { useChatPolling: noop } }), pullToRefresh: { useRefreshEvent: noop },
    useTurnOptions: { useTurnOptions: () => [{}, noop, noop] },
    deviceJobsModel: { jobState: () => null, readJobs: () => [] }, deviceTurnView: { turnView: () => null, turnBlocks: () => [] },
    mobileDeviceChats: { knownSeqs: () => "", mergeJobs: () => [], partialJobIds: () => [], serverAnswerPending: () => false },
    pendingWriteApprovals: { pendingWrites: () => [], pendingWritePlans: () => [] },
    workflowProposalPhone: { phoneProposal: () => null, proposalStillOpen: () => false },
    chatPageMessages: { readMessages: () => [] }, mobileChatBrowser: { selecting: () => false, copy: noop, theme: () => "dark" },
    mobileFilesArtifacts: { codeChanges: () => [], claudeArtifacts: () => [], macFiles: () => [], serverArtifacts: () => [] },
    mobileUsageModel: { compactions: () => ({}), contextUsage: () => null },
    mobileTurnOptions: { routeSuggestion: () => null, modelChosenOn: () => false },
    MarkdownRenderer: { MarkdownRenderer: box("markdown") }, Artifacts: { Artifacts: box("artifacts") },
    MacFiles: { MacFiles: box("files") }, ServerOptionsBar: { ServerOptionsBar: box("server") },
    TurnOptionsBar: { TurnOptionsBar: box("turn") }, WriteApprovalCard: { WriteApprovalCard: box("write") },
    WritePlanApprovalCard: { WritePlanApprovalCard: box("plan") }, WorkflowProposalCard: { WorkflowProposalCard: box("proposal") },
    ChatPageHeader: { ChatPageHeader: box("header") }, HandIntoPool: { HandIntoPool: box("pool") },
    JobApprovals: { JobApprovals: box("approvals") }, JobCodeChanges: { JobCodeChanges: box("changes") }, icons: { Icon: icon },
  }, timers ? { window: {
    localStorage: { getItem: () => null, setItem: noop }, setTimeout: (run) => timers.push(run), clearTimeout: noop, open: noop,
  } } : {});
  const open = (sessionId = "s1", more = {}) =>
    render(ChatPage, { sessionId, title: "T", projectId: "p1", onBack: noop, onServer: true, ...more });
  return { bodies, replyDraft, open, keys: () => bodies.map((body) => body.idempotency_key) };
}
const press = (view) => settle(() => button(view, "Send").props.onClick());
const close = (view) => act(() => view.unmount());

test("a retry after a lost answer keeps its key, also when the chat was left; the next message gets a new one", async () => {
  const app = phone({ send: async (attempt) => { if (attempt < 3) throw lost(); return {}; } });
  const first = await app.open();
  type(first, "Continue");
  await press(first);
  assert.match(alertText(first), /not sent/);
  await press(first);
  close(first);
  const again = await app.open();
  assert.equal(field(again).props.value, "Continue", "the unsent reply is still there");
  await press(again);
  assert.equal(field(again).props.value, "");
  type(again, "Continue");
  await press(again);
  const [one, two, three, next] = app.keys();
  assert.ok(one);
  assert.deepEqual([two, three], [one, one]);
  assert.notEqual(next, one, "the same words sent on purpose are another message");
  close(again);
});

test("an edited reply and another chat do not reuse the key", async () => {
  const app = phone({ send: async () => { throw lost(); } });
  const first = await app.open("s1");
  type(first, "One");
  await press(first);
  type(first, "Two");
  await press(first);
  type(first, "One");
  await press(first);
  close(first);
  const other = await app.open("s2");
  assert.equal(field(other).props.value, "", "a draft stays in its own chat");
  type(other, "One");
  await press(other);
  const [one, two, back, elsewhere] = app.keys();
  assert.equal(back, one, "the first text again is the first request again");
  assert.equal(new Set([one, two, elsewhere]).size, 3);
  close(other);
});

test("two taps send once and a chat reopened during the send waits for it", async () => {
  const answer = deferred();
  const app = phone({ send: () => answer.promise });
  const first = await app.open();
  type(first, "Go");
  const tap = button(first, "Send").props.onClick;
  await settle(() => { tap(); tap(); });
  assert.equal(app.bodies.length, 1);
  close(first);
  const again = await app.open();
  assert.equal(button(again, "Send").props.disabled, true);
  await settle(() => answer.done({}));
  assert.equal(field(again).props.value, "", "the delivered text does not stay for a second send");
  type(again, "Next");
  assert.equal(button(again, "Send").props.disabled, false);
  close(again);
});

for (const outcome of ["done", "fail"]) {
  test(`a late ${outcome === "done" ? "answer" : "error"} leaves a newer draft and another chat alone`, async () => {
    const answer = deferred();
    const app = phone({ send: () => answer.promise });
    const first = await app.open("s1");
    type(first, "Old");
    await press(first);
    type(first, "Newer words");
    close(first);
    const other = await app.open("s2");
    type(other, "Other chat");
    await settle(() => answer[outcome](outcome === "done" ? {} : lost()));
    assert.equal(field(other).props.value, "Other chat");
    assert.equal(alertText(other), "");
    close(other);
    const back = await app.open("s1");
    assert.equal(field(back).props.value, "Newer words");
    close(back);
  });
}

test("a failed reload after the send does not claim the message was not sent", async () => {
  const app = phone({ loadMessages: async () => { throw lost(); } });
  const view = await app.open();
  type(view, "Go");
  await press(view);
  assert.equal(alertText(view), "");
  assert.equal(field(view).props.value, "");
  close(view);
});

test("a load error goes with the next good poll; a send error stays", async () => {
  const timers = [];
  let online = true;
  const app = phone({
    timers, send: async () => { throw lost(); },
    loadMessages: async () => { if (!online) throw lost(); return { messages: [] }; },
  });
  const view = await app.open();
  const poll = async (reachable) => { online = reachable; await settle(() => timers.at(-1)()); await flush(); };
  await poll(false);
  assert.match(alertText(view), /Could not load the chat/);
  await poll(true);
  assert.equal(alertText(view), "");
  type(view, "Go");
  await press(view);
  assert.match(alertText(view), /not sent/);
  await poll(false);
  await poll(true);
  assert.match(alertText(view), /not sent/);
  close(view);
});

test("a taken-over session says when a send may have arrived, and names a refusal", async () => {
  const answers = [lost(), refused(502), refused(409, "device_job_busy")];
  const app = phone({ takeOver: async () => { throw answers.shift(); } });
  const view = await app.open("t1", { localSessionId: "l1" });
  type(view, "Go");
  for (const expected of [/may have gone through/, /may have gone through/, /^device job busy$/]) {
    await press(view);
    assert.match(alertText(view), expected);
    assert.equal(field(view).props.value, "Go");
  }
  close(view);
});

test("signing out forgets the unsent replies", async () => {
  const app = phone();
  const view = await app.open();
  type(view, "Private words");
  close(view);
  const { clearMobileAppData } = load("mobile/mobileAppLoad.ts", { replyDraft: app.replyDraft }, { navigator: {} });
  clearMobileAppData(new Proxy({}, { get: () => noop }));
  const next = await app.open();
  assert.equal(field(next).props.value, "");
  close(next);
});

// ---- the live session's message and pictures ----------------------------------------------------

function liveComposer({ sendLive, shrinkPicture = async () => "new" }) {
  const state = { draft: "Look", pictures: [{ key: "a", preview: "", data: "old" }], error: "" };
  const setter = (name) => (next) => { state[name] = typeof next === "function" ? next(state[name]) : next; };
  const { liveComposeActions } = load("mobile/liveComposeActions.ts", {
    mobileApi: { sendLive }, pictures: { MAX_PICTURES: 3, shrinkPicture },
  });
  const inFlight = { current: false };
  const actions = () => liveComposeActions({
    session: { deviceId: "d", peer: "p" }, draft: state.draft, setDraft: setter("draft"), busy: false, setBusy: noop,
    pictures: state.pictures, setPictures: setter("pictures"), setError: setter("error"), picker: { current: null },
    inFlight, refresh: async () => {},
  });
  return { state, actions };
}

test("a delivered live message removes only the text and pictures it carried", async () => {
  const answer = deferred();
  const picture = deferred();
  const sent = [];
  const { state, actions } = liveComposer({
    sendLive: (...args) => { sent.push(args); return answer.promise; }, shrinkPicture: () => picture.promise,
  });
  const { attach, submit } = actions();
  const attaching = attach([{ name: "b.png" }]);
  await submit();
  assert.equal(sent.length, 0, "wait for selected pictures");
  picture.done("new");
  await attaching;
  const ready = actions();
  const sending = ready.submit();
  await ready.submit();
  assert.equal(sent.length, 1, "a second tap before the next render");
  assert.deepEqual([...sent[0][3]], ["old", "new"]);
  state.pictures = [...state.pictures, { key: "next", data: "new" }];
  state.draft = "Newer";
  answer.done({});
  await sending;
  assert.equal(state.draft, "Newer");
  assert.equal(JSON.stringify(state.pictures.map((item) => item.data)), JSON.stringify(["new"]));
  await actions().submit();
  assert.equal(state.draft, "");
  assert.equal(state.pictures.length, 0);
});

test("a live message without an answer keeps its text and pictures and says it may have arrived", async () => {
  const { state, actions } = liveComposer({ sendLive: async () => { throw lost(); } });
  await actions().submit();
  assert.match(state.error, /may have gone through/);
  assert.equal(state.draft, "Look");
  assert.equal(state.pictures.length, 1);
});

// ---- late starts do not replace another page ----------------------------------------------------

async function localPage(takeOver, opened) {
  const { LocalSessionPage } = load("mobile/LocalSessionPage.tsx", {
    mobileApi: { takeOver }, mobileDeviceChats: { billingLabel: () => "" }, mobileUsageModel: { shortTime: () => "" }, icons: { Icon: icon },
  });
  return render(LocalSessionPage, { session: { id: "l1", title: "L", online: true, takeoverAllowed: true }, onBack: noop,
    onStarted: (id) => opened.push(id) });
}

async function forkPage(forkLive, opened) {
  const state = { messages: [], running: true, status: "", draft: "Go", setDraft: noop, busy: false, setBusy: noop, error: "",
    setError: noop, pictures: [], setPictures: noop, progress: [], forking: false, setForking: noop, allSteps: false,
    setAllSteps: noop, openKeys: new Set(), toggle: noop, picker: { current: null }, end: { current: null }, seen: {},
    inFlight: { current: false }, refresh: async () => {} };
  const { LivePage } = load("mobile/LivePage.tsx", {
    mobileApi: { forkLive }, useLiveSession: { useLiveSession: () => state }, useFollowBottom: { useFollowBottom: () => [false, noop] },
    liveComposeActions: { liveComposeActions: () => ({ attach: noop, submit: noop }) }, LiveSteps: {}, liveMessageView: {},
    icons: { Icon: icon }, RunLine: { RunLineSubline: box("line") }, engineSeatModel: { runLine: () => "" },
    mobileChatBrowser: { copy: noop }, mobileLiveProgress: { progressSteps: () => [], groupSteps: () => [] },
    liveTimeline: { buildLiveTimeline: () => [] },
  });
  return render(LivePage, { session: { name: "S" }, onBack: noop, onForked: (started) => opened.push(started.thread_id) });
}

for (const [name, open, label] of [["take-over", localPage, "Send"], ["fork", forkPage, "Fork with this message"]]) {
  test(`a ${name} starts once, opens its chat, and opens nothing after its page was left`, async () => {
    for (const leaves of [false, true]) {
      const answer = deferred();
      const opened = [];
      let calls = 0;
      const view = await open(() => { calls += 1; return answer.promise; }, opened);
      if (name === "take-over") type(view, "Go");
      const tap = button(view, label).props.onClick;
      await settle(() => { tap(); tap(); });
      assert.equal(calls, 1);
      if (leaves) close(view);
      await settle(() => answer.done({ thread_id: "t1" }));
      assert.deepEqual(opened, leaves ? [] : ["t1"]);
      if (!leaves) close(view);
    }
  });
}

test("a new chat that started keeps the different message written meanwhile, under a new key", async () => {
  const newChatDraft = load("mobile/newChatDraft.ts");
  const answer = deferred();
  const { startNewChat } = load("mobile/newChatStart.ts", { newChatDraft, mobileApi: { send: () => answer.promise } });
  const draft = newChatDraft.openNewChatDraft("p1", [{ id: "p1" }]);
  newChatDraft.writeNewChatPrompt(draft, "First");
  const state = { draft, prompt: "First", busy: false, setBusy: noop, setError: noop, projectId: "p1", serverOptions: {}, turnOptions: {} };
  const starting = startNewChat(state, { onServer: true, device: null, blocked: "" }, noop);
  const key = newChatDraft.newChatKey(draft, "p1");
  newChatDraft.writeNewChatPrompt(draft, "Second");
  answer.done({ selectedSession: { id: "s1" } });
  await starting;
  const kept = newChatDraft.openNewChatDraft("p1", [{ id: "p1" }]);
  assert.equal(kept.prompt, "Second");
  assert.notEqual(newChatDraft.newChatKey(kept, "p1"), key);
});
