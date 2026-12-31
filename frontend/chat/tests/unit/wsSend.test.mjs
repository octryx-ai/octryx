// Run: node --import ./tests/unit/register-ts.mjs --test tests/unit/wsSend.test.mjs
// A send or retry answered after a chat or workspace switch refreshes the chat list only; the send state is per chat.
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { test } from "node:test";
import { createElement } from "react";
import TestRenderer from "react-test-renderer";
import { loadStubbed } from "./adminGuardStubLoader.mjs";
import { SRC } from "./settingsRenderHarness.mjs";

const { act } = TestRenderer;
globalThis.IS_REACT_ACT_ENVIRONMENT = true;
const ignore = () => {};
const read = (relative) => fs.readFileSync(path.join(SRC, relative), "utf8");

function browser(search = "") {
  const store = new Map();
  return {
    location: { search },
    localStorage: {
      getItem: (key) => store.get(key) ?? null, setItem: (key, value) => store.set(key, value), removeItem: (key) => store.delete(key),
    },
  };
}

// Records every setter call by name; the answer of the request is `respond`.
function recorder(respond, window) {
  const calls = [];
  const note = (name) => (...values) => { calls.push([name, ...values]); };
  const mocks = {
    "/chatApiClient": { readJson: respond, chatApiPath: (value) => `/chat/api${value}` },
    "/executionTarget": {
      readExecutionTarget: () => ({ kind: "device", deviceId: "d1", modelChosen: true }), executionTargetSendFields: () => ({}),
      hasExecutionTarget: () => false, spendModelPick: ignore,
      adoptNewThreadTarget: note("adoptTarget"), setExecutionTarget: note("setTarget"),
    },
    "/workflowProposalAnswer": { postProposalAnswer: respond },
  };
  const setters = Object.fromEntries(["setComposerValue", "setDraftAttachments", "setEditingMessage", "setSending",
    "setPendingPrompt", "setError", "setGenerateTaskResult", "applyState", "refreshThreadList"].map((name) => [name, note(name)]));
  return {
    calls, setters, load: (file) => loadStubbed(file, [], { window }, mocks),
    count: (name) => calls.filter(([called]) => called === name).length,
    last: (name) => calls.filter(([called]) => called === name).at(-1)?.[1],
  };
}

function sendArgs(record, extra) {
  return {
    composerValue: "Plan the week", draftAttachments: [], editingMessage: null, selectedSession: null, selectedProjectId: "ws-a",
    selectedRuntimeTargetId: "", selectedThinkingLevel: "light", selectedAgentId: "", selectedWorkflowKey: "",
    routingOverridesEnabled: false, sending: false, composerHistory: [], setComposerHistory: ignore, setComposerHistoryIndex: ignore,
    composerNavigationDraftRef: { current: "" }, composerDraftKey: "draft:a", chatHistoryStorageKey: "history",
    sendGuard: { inFlight: false, draftKey: null }, ...record.setters, ...extra,
  };
}

async function send({ search = "", during = ignore, ...extra } = {}) {
  const window = browser(search);
  const record = recorder(async () => { during(window); return { selectedSession: { id: "s1" } }; }, window);
  const args = sendArgs(record, extra);
  await record.load("chat/messageSendActions.ts").sendMessage(args);
  return { ...record, guard: args.sendGuard };
}

function assertListOnly(record) {
  for (const name of ["applyState", "setDraftAttachments", "adoptTarget"]) assert.equal(record.count(name), 0, name);
  assert.equal(record.count("refreshThreadList"), 1);
  assert.equal(record.last("setSending"), false);
  assert.equal(record.last("setPendingPrompt"), null);
}

test("a send that succeeds after the switch frees its guard and refreshes the list only", async () => {
  const late = await send({ ownsDraft: () => false });
  assertListOnly(late);
  assert.equal(late.count("setEditingMessage"), 0);
  assert.equal(late.guard.inFlight, false);
  assert.equal(late.guard.draftKey, null);
  assert.equal(late.last("setTarget"), "s1", "the created chat keeps the target it was sent with");
});

test("a new chat that is still shown moves on to its created chat", async () => {
  const shown = await send({ search: "?new=true&project_id=ws-a", ownsDraft: () => true });
  const [, state, search] = shown.calls.find(([name]) => name === "applyState");
  assert.equal(state.selectedSession.id, "s1");
  assert.equal(search, "?session_id=s1");
  assert.equal(shown.count("adoptTarget"), 1);
  assert.equal(shown.count("setDraftAttachments"), 1);
  assert.equal(shown.count("refreshThreadList"), 0);
  assert.equal(shown.last("setSending"), false);
});

test("a switch that is still loading already ends ownership", async () => {
  const goTo = (search) => (window) => { window.location.search = search; };
  assertListOnly(await send({ ownsDraft: () => true, during: goTo("?session_id=s2") }));
  assertListOnly(await send({ ownsDraft: () => true, selectedSession: { id: "s1" }, search: "?session_id=s1",
    during: goTo("?new=true&project_id=ws-b") }));
});

test("another area or an address left over from before is not a chat switch", async () => {
  const area = await send({ search: "?session_id=s1", selectedSession: { id: "s1" }, ownsDraft: () => true,
    during: (window) => { window.location.search = "?area=work"; } });
  assert.equal(area.count("applyState"), 1);
  const leftover = await send({ search: "?new=true&project_id=ws-b", ownsDraft: () => true });
  assert.equal(leftover.count("applyState"), 1);
});

test("a workflow answer that arrives after the switch does not reopen its chat", async () => {
  const window = browser("?session_id=s1");
  const record = recorder(async () => ({ selectedSession: { id: "s1" } }), window);
  const { answerWorkflowProposal } = record.load("chat/messageSendActions.ts");
  await answerWorkflowProposal(sendArgs(record, { selectedSession: { id: "s1" }, ownsDraft: () => false }),
    { path: "/answer", body: { decision: "accept" } });
  assert.equal(record.count("applyState"), 0);
  assert.equal(record.count("refreshThreadList"), 1);
  assert.equal(record.last("setSending"), false);
});

async function retry(ownsDraft) {
  const window = browser("?session_id=s1");
  const record = recorder(async () => ({ selectedSession: { id: "s1" } }), window);
  const { createSessionRetryHandlers } = record.load("chat/useSessionActions.retry.ts");
  await createSessionRetryHandlers({ selectedSession: { id: "s1" }, sending: false, handleSend: ignore, ownsDraft, ...record.setters })
    .handleRetryFromMessage("m1", "Again");
  return record;
}

test("a retry follows the same rule", async () => {
  assertListOnly(await retry(() => false));
  const shown = await retry(() => true);
  assert.equal(shown.count("applyState"), 1);
  assert.equal(shown.count("setDraftAttachments"), 0, "a retry leaves the composer intact");
  assert.equal(shown.count("refreshThreadList"), 0);
  assert.equal(shown.last("setSending"), false);
});

test("sending, the pending prompt and errors stay with the chat they belong to", () => {
  const { useScopedSendState } = loadStubbed("chat/scopedSendState.ts", []);
  let state;
  function Probe({ scope }) { state = useScopedSendState(scope); return null; }
  let view;
  const show = (scope) => act(() => view.update(createElement(Probe, { scope })));
  const shown = () => [state.sending, state.pendingPrompt, state.error];
  act(() => { view = TestRenderer.create(createElement(Probe, { scope: "new:a" })); });
  const { sendSetters, setError } = state;
  act(() => { sendSetters.setSending(true); sendSetters.setPendingPrompt("Plan"); });
  assert.deepEqual(shown(), [true, "Plan", null]);
  show("new:b");
  assert.deepEqual(shown(), [false, null, null]);
  act(() => state.sendSetters.setSending(true));
  act(() => { sendSetters.setSending(false); sendSetters.setPendingPrompt(null); sendSetters.setError("Offline"); });
  assert.deepEqual(shown(), [true, null, null], "the late failure of a does not touch b");
  assert.equal(state.setError, setError, "the shared setter is stable");
  act(() => setError("Load failed"));
  assert.equal(state.error, "Load failed", "a load error belongs to the chat on screen");
  show("new:a");
  assert.deepEqual(shown(), [false, null, "Offline"]);
  act(() => view.unmount());
});

test("the list refresh replaces the chat lists and nothing else", async () => {
  const urls = [];
  const answer = { selectedSession: { id: "s9" }, selectedProjectId: "ws-z", archivedThreads: [], archivedThreadCount: 3,
    activeThreadGroups: [{ projectId: "ws-a", projectName: "A", sessions: [{ id: "s1" }] }] };
  const load = (readJson) => loadStubbed("chat/refreshThreadList.ts", [], { window: browser("?session_id=s2") },
    { "/chatApiClient": { chatApiPath: (value) => `/chat/api${value}`, readJson } }).refreshThreadList;
  let state = { selectedSession: { id: "s2" }, selectedProjectId: "ws-b", activeThreadGroups: [] };
  const setState = (update) => { state = update(state); };
  await load(async (url) => { urls.push(url); return answer; })(setState);
  assert.deepEqual(urls, ["/chat/api/bootstrap?session_id=s2"]);
  assert.equal(state.activeThreadGroups[0].sessions[0].id, "s1");
  assert.equal(state.archivedThreadCount, 3);
  assert.equal(state.selectedSession.id, "s2");
  assert.equal(state.selectedProjectId, "ws-b");
  const before = state;
  await load(async () => { throw new Error("Offline"); })(setState);
  assert.equal(state, before, "a failed refresh keeps the list");
});

test("the container hands sends and retries the setters of their own chat", () => {
  const wiring = read("chat/appContainerHookArgs.ts");
  assert.match(wiring, /setSending: state\.sendSetters\.setSending/);
  assert.match(wiring, /setSendError: state\.sendSetters\.setError/);
  assert.match(wiring, /refreshThreadList\(state\.setChatState\)/);
  assert.match(read("chat/useAppContainerActions.ts"), /useSessionActions\(\{ \.\.\.sessionArgs\(args, handleSend\), ownsDraft \}\)/);
});

test("a workflow action never takes a pending draft or its attachments, including on failure", async () => {
  for (const fails of [false, true]) {
    const window = browser("");
    window.localStorage.setItem("draft:a", "Keep this");
    let body;
    const record = recorder(async (_, init) => {
      body = init.body;
      if (fails) throw new Error("Offline");
      return { selectedSession: { id: "s1" } };
    }, window);
    const args = sendArgs(record, {
      selectedSession: { id: "s1" }, composerValue: "Keep this",
      draftAttachments: [{ name: "private.txt", path: "/private.txt" }],
    });
    await record.load("chat/messageSendActions.ts").sendMessage(args, "Continue workflow");
    assert.match(body, /Continue workflow/);
    assert.doesNotMatch(body, /private.txt|Keep this|Attached workspace files/);
    assert.equal(record.count("setComposerValue"), 0);
    assert.equal(record.count("setDraftAttachments"), 0);
    assert.equal(window.localStorage.getItem("draft:a"), "Keep this");
  }
});
