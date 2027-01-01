// Run: node --import ./tests/unit/register-ts.mjs --test tests/unit/chat20Safety.test.mjs
// Session actions answered after a chat or workspace switch leave the chat on screen alone and end their own state.
import assert from "node:assert/strict";
import { test } from "node:test";
import { loadStubbed } from "./adminGuardStubLoader.mjs";

const ignore = () => {};
const SETTERS = ["setSending", "setPendingPrompt", "setError", "setEditingMessage", "setGenerateTaskResult", "setComposerValue",
  "applyState", "loadState", "refreshThreadList"];

// `mode` picks the coordinator contract; `during` runs while a request is open and `fails` rejects it.
function setup({ mode = "direct", canStop = true, during = ignore, fails = () => false, ownsDraft = () => true, running = false } = {}) {
  const window = {
    location: { search: "?session_id=s1" },
    localStorage: { getItem: () => null, setItem: ignore, removeItem: ignore },
  };
  const calls = [];
  const urls = [];
  const note = (name) => (...values) => { calls.push([name, ...values]); };
  const contract = { root_session_id: "s1", coordinator_mode: mode, can_stop: canStop, aggregate_status: "completed" };
  const readJson = async (url) => {
    urls.push(url);
    during(window, url);
    if (fails(url)) throw new Error("Offline");
    if (url.endsWith("/coordinator-status")) return contract;
    if (url.endsWith("/coordinator-control")) return { contract };
    if (url.endsWith("/generate-task")) return { task_id: "t1", task_name: "Task", task_url: "/tasks/t1" };
    if (url.includes("/generate-from-session/")) return { flow: { id: "f1", name: "Flow" } };
    return { selectedSession: { id: "s1" } };
  };
  const args = {
    selectedSession: { id: "s1" }, selectedSessionIsRunning: running, selectedSessionIsArchived: false, selectedProjectId: "ws-a",
    selectedRuntimeTargetId: "", selectedThinkingLevel: "light", selectedAgentId: "", renameValue: "Title", sending: false,
    composerValue: "", draftAttachments: [], editingMessage: null, handleSend: ignore, ownsDraft,
    ...Object.fromEntries(SETTERS.map((name) => [name, note(name)])),
  };
  const load = (file) => loadStubbed(file, [], { window }, {
    "/chatApiClient": { readJson, chatApiPath: (value) => `/chat/api${value}` },
    "/turnExecutionRefreshSignal": { emitTurnExecutionRefresh: note("turnRefresh") },
    "/approvalCardActions": { approvalDecisionErrorText: (decision, status, message) => message },
    "/executionTarget": {}, "/workflowProposalAnswer": {},
  });
  return {
    urls, args, load,
    actions: () => load("chat/useSessionActions.handlers.ts").createSessionActionHandlers(args),
    generate: (prompt) => load("chat/messageSendActions.ts").sendMessage({ ...args, composerValue: prompt }),
    count: (name) => calls.filter(([called]) => called === name).length,
    last: (name) => calls.filter(([called]) => called === name).at(-1)?.[1],
  };
}

const ACTIONS = {
  continue: { run: (actions) => actions.handleContinue(), sends: true },
  stop: { run: (actions) => actions.handleStop(), running: true },
  rename: { run: (actions) => actions.handleRename({ preventDefault: ignore }) },
  feedback: { run: (actions) => actions.handleSubmitMessageFeedback("m1", { rating: "up" }), rejects: true },
  approve: { run: (actions) => actions.handleApprovalDecision({ id: "a1" }, "approve") },
  reject: { run: (actions) => actions.handleApprovalDecision({ id: "a1" }, "reject") },
  always: { run: (actions) => actions.handleApprovalDecision({ id: "a1" }, "always") },
};
const goTo = (search) => (window) => { window.location.search = search; };
const SWITCHES = {
  "the composer shows another chat": { ownsDraft: () => false },
  "another chat is loading": { during: goTo("?session_id=s2") },
  "a new chat of another workspace is loading": { during: goTo("?new=true&project_id=ws-b") },
};

for (const [name, action] of Object.entries(ACTIONS)) {
  for (const [reason, change] of Object.entries(SWITCHES)) {
    test(`${name}: a late answer refreshes the list only when ${reason}`, async () => {
      const late = setup({ running: action.running, ...change });
      await action.run(late.actions());
      assert.equal(late.count("applyState"), 0);
      assert.equal(late.count("loadState"), 0);
      assert.equal(late.count("refreshThreadList"), 1);
      if (action.sends) assert.equal(late.last("setSending"), false);
    });
  }

  test(`${name}: an answer for the shown chat is applied`, async () => {
    const shown = setup({ running: action.running });
    await action.run(shown.actions());
    assert.equal(shown.count("applyState"), 1);
    assert.equal(shown.count("refreshThreadList"), 0);
    if (action.sends) assert.equal(shown.last("setSending"), false);
  });

  test(`${name}: a late failure is reported to its own chat and changes nothing else`, async () => {
    const failed = setup({ running: action.running, ownsDraft: () => false, fails: (url) => !url.endsWith("/coordinator-status") });
    if (action.rejects) await assert.rejects(action.run(failed.actions()), /Offline/);
    else {
      await action.run(failed.actions());
      assert.equal(failed.last("setError"), "Offline");
    }
    assert.equal(failed.count("applyState"), 0);
    if (action.sends) assert.equal(failed.last("setSending"), false);
  });
}

test("a switch during the status request still stops the chat the user asked to stop", async () => {
  const late = setup({ running: true, during: (window, url) => {
    if (url.endsWith("/coordinator-status")) window.location.search = "?session_id=s2";
  } });
  await late.actions().handleStop();
  assert.equal(late.urls.at(-1), "/chat/api/sessions/s1/stop");
  assert.equal(late.count("applyState"), 0);
  assert.equal(late.count("refreshThreadList"), 1);
});

test("a coordinator stop reloads its root chat only while the chat is shown", async () => {
  const late = setup({ mode: "deterministic_workflow", running: true, during: goTo("?session_id=s2") });
  await late.actions().handleStop();
  assert.equal(late.urls.at(-1), "/api/v1/sessions/s1/coordinator-control");
  assert.equal(late.count("loadState"), 0);
  assert.equal(late.count("refreshThreadList"), 1);
  assert.equal(late.last("setSending"), false);

  const shown = setup({ mode: "deterministic_workflow", running: true });
  await shown.actions().handleStop();
  assert.equal(shown.last("loadState"), "?session_id=s1");
  assert.equal(shown.count("refreshThreadList"), 0);
  assert.equal(shown.last("setSending"), false);
});

test("a decided approval signals its own session, also after a switch", async () => {
  const late = setup({ ownsDraft: () => false });
  await ACTIONS.approve.run(late.actions());
  assert.equal(late.last("turnRefresh"), "s1");
});

for (const [prompt, taskName] of [["/generate-task-from-chat", "Task"], ["/generate-workflow", "Flow"]]) {
  test(`${prompt}: the result notice appears only in the chat it was made from`, async () => {
    for (const change of Object.values(SWITCHES)) {
      const late = setup(change);
      await late.generate(prompt);
      assert.equal(late.count("setGenerateTaskResult"), 2, "reset then update the originating chat");
      assert.equal(late.last("setGenerateTaskResult").taskName, taskName);
      assert.equal(late.count("setComposerValue"), 1, "the draft of the other chat stays");
      assert.equal(late.last("setSending"), false);
    }
    const shown = setup();
    await shown.generate(prompt);
    assert.equal(shown.last("setGenerateTaskResult").taskName, taskName);
    assert.equal(shown.last("setSending"), false);
  });

  test(`${prompt}: a late failure ends sending and is reported to its own chat`, async () => {
    const failed = setup({ ownsDraft: () => false, fails: () => true });
    await failed.generate(prompt);
    assert.equal(failed.last("setError"), "Offline");
    assert.equal(failed.last("setSending"), false);
    assert.equal(failed.last("setGenerateTaskResult"), null);
  });
}
