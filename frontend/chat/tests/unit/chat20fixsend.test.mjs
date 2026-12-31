// Run: node --import ./tests/unit/register-ts.mjs --test tests/unit/chat20fixsend.test.mjs
// Attachments, the edited message and generated notices stay with their chat; a changed message never reuses a send key.
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { test } from "node:test";
import { createElement, useState } from "react";
import TestRenderer from "react-test-renderer";
import { loadStubbed } from "./adminGuardStubLoader.mjs";
import { SRC } from "./settingsRenderHarness.mjs";

const { act } = TestRenderer;
globalThis.IS_REACT_ACT_ENVIRONMENT = true;
const ignore = () => {};
const read = (relative) => fs.readFileSync(path.join(SRC, relative), "utf8");
const FILE = { id: "f1", name: "notes.txt", path: "/w/notes.txt", relativePath: "notes.txt", mediaType: "text/plain", sizeBytes: 3 };
const EDIT = { id: "m1", content: "First version" };

// The real send, draft and scope hooks around one composer; every request waits until the test answers it.
function mountChats() {
  const store = new Map();
  const events = new Map();
  const window = {
    addEventListener: (type, handler) => events.set(type, handler),
    removeEventListener: (type) => events.delete(type),
    location: { search: "?session_id=s1" },
    localStorage: {
      getItem: (key) => store.get(key) ?? null, setItem: (key, value) => store.set(key, value), removeItem: (key) => store.delete(key),
    },
  };
  const requests = [];
  const readJson = (url, init) => new Promise((resolve, reject) => {
    requests.push({ url, body: JSON.parse(init.body), resolve, reject });
  });
  const load = (file) => loadStubbed(file, [], { window }, {
    "/chatApiClient": { readJson, chatApiPath: (value) => `/chat/api${value}` },
    "/executionTarget": {
      readExecutionTarget: () => ({ kind: "server" }), executionTargetSendFields: () => ({}), hasExecutionTarget: () => false,
      spendModelPick: ignore, adoptNewThreadTarget: ignore, setExecutionTarget: ignore,
    },
    "/workflowProposalAnswer": { postProposalAnswer: ignore },
  });
  const { useScopedComposerDraft } = load("chat/scopedComposerDraft.ts");
  const { useScopedSendState } = load("chat/scopedSendState.ts");
  const { composerDraftScope, useDraftOwnership, useScopedSendGuard } = load("chat/composerDraftOwnership.ts");
  const { useComposerDraftLifecycle } = load("chat/useComposerDraftLifecycle.ts");
  const { sendMessage } = load("chat/messageSendActions.ts");
  const app = { requests };

  function Probe({ userId, sessionId }) {
    const scope = composerDraftScope(sessionId, "ws-a");
    const draft = useScopedComposerDraft(userId, scope);
    const state = useScopedSendState(scope);
    const sendGuard = useScopedSendGuard(scope);
    const ownsDraft = useDraftOwnership(scope);
    const [value, setValue] = useState("");
    const [refs] = useState(() => ({ navigation: { current: "" }, textarea: { current: null } }));
    const { composerDraftKey } = useComposerDraftLifecycle({
      userId, selectedSessionId: sessionId, selectedProjectId: "ws-a", selectedRuntimeTargetId: "", selectedModeKey: "",
      composerValue: value, setComposerValue: setValue, setDraftAttachments: ignore, setComposerHistoryIndex: ignore,
      composerNavigationDraftRef: refs.navigation, textareaRef: refs.textarea,
    });
    Object.assign(app, draft, { value, setValue, state });
    app.send = (prompt) => sendMessage({
      ...draft, ...state.sendSetters, composerValue: prompt ?? value, setComposerValue: setValue, composerDraftKey, sendGuard, ownsDraft,
      selectedSession: sessionId ? { id: sessionId } : null, selectedProjectId: "ws-a", selectedRuntimeTargetId: "",
      selectedThinkingLevel: "light", selectedAgentId: "", selectedWorkflowKey: "", routingOverridesEnabled: false,
      sending: state.sending, composerHistory: [], setComposerHistory: ignore, setComposerHistoryIndex: ignore,
      composerNavigationDraftRef: refs.navigation, chatHistoryStorageKey: "history", applyState: ignore, refreshThreadList: ignore,
    });
    return null;
  }

  let props = { userId: "u1", sessionId: "s1" };
  let view;
  act(() => { view = TestRenderer.create(createElement(Probe, props)); });
  app.show = (next) => {
    props = { ...props, ...next };
    window.location.search = props.sessionId ? `?session_id=${props.sessionId}` : "?new=true&project_id=ws-a";
    act(() => view.update(createElement(Probe, props)));
  };
  app.guarded = () => events.has("beforeunload");
  app.write = (value, { files = [], edit = null } = {}) => act(() => {
    app.setValue(value);
    app.setDraftAttachments(files);
    app.setEditingMessage(edit);
  });
  app.start = async (prompt) => {
    let done;
    await act(async () => { done = app.send(prompt); });
    const request = requests.at(-1);
    const finish = (settle) => act(async () => { settle(); await done; });
    return {
      ...request,
      succeed: (answer = { selectedSession: { id: "s1" } }) => finish(() => request.resolve(answer)),
      fail: () => finish(() => request.reject(new Error("Offline"))),
    };
  };
  app.close = () => act(() => view.unmount());
  return app;
}

for (const [prompt, answer] of [
  ["/generate-task-from-chat", { task_id: "t1", task_name: "Result", task_url: "/tasks/t1" }],
  ["/generate-workflow", { flow: { id: "f1", name: "Result" } }],
]) {
  test(`${prompt}: a result that arrives after a switch waits in its own chat`, async () => {
    const app = mountChats();
    const request = await app.start(prompt);
    app.show({ sessionId: "s2" });
    await request.succeed(answer);
    assert.equal(app.state.generateTaskResult, null, "the other chat shows no notice");
    app.show({ sessionId: "s1" });
    assert.equal(app.state.generateTaskResult.taskName, "Result");
    assert.equal(app.state.sending, false);
    app.close();
  });
}

test("a send that fails after a switch keeps its text, attachments and edit, and is retried as the same edit", async () => {
  const app = mountChats();
  app.write("Second version", { files: [FILE], edit: EDIT });
  const request = await app.start();
  app.show({ sessionId: "s2" });
  await request.fail();
  assert.equal(app.value, "");
  assert.equal(app.draftAttachments.length, 0);
  assert.equal(app.editingMessage, null);
  app.show({ sessionId: "s1" });
  assert.equal(app.value, "Second version");
  assert.deepEqual([...app.draftAttachments], [FILE]);
  assert.equal(app.editingMessage, EDIT);
  assert.equal(app.state.error, "Offline");
  const retry = await app.start();
  assert.equal(retry.url, "/chat/api/sessions/s1/messages/m1/rerun");
  assert.match(retry.body.prompt, /notes\.txt/);
  await retry.succeed();
  assert.equal(app.draftAttachments.length, 0);
  assert.equal(app.editingMessage, null);
  app.close();
});

test("unsent attachments and an open edit survive leaving the chat, also with browser Back", () => {
  const app = mountChats();
  app.write("Second version", { files: [FILE], edit: EDIT });
  app.show({ sessionId: null });
  assert.equal(app.draftAttachments.length, 0);
  assert.equal(app.editingMessage, null);
  assert.equal(app.guarded(), true);
  app.show({ sessionId: "s1", userId: "u2" });
  assert.equal(app.guarded(), false);
  assert.equal(app.draftAttachments.length, 0, "another user never sees them");
  assert.equal(app.editingMessage, null);
  app.show({ userId: "u1" });
  assert.equal(app.draftAttachments.length, 1);
  assert.equal(app.editingMessage, EDIT);
  app.close();
});

test("a send delivered after a switch clears its own draft only", async () => {
  const app = mountChats();
  app.write("Second version", { files: [FILE], edit: EDIT });
  const request = await app.start();
  app.show({ sessionId: "s2" });
  app.write("Other", { files: [{ ...FILE, id: "f2" }] });
  await request.succeed();
  assert.equal(app.draftAttachments.length, 1, "the chat on screen keeps its attachments");
  app.show({ sessionId: "s1" });
  assert.equal(app.value, "");
  assert.equal(app.draftAttachments.length, 0);
  assert.equal(app.editingMessage, null);
  app.close();
});

test("only an unchanged retry in the same chat keeps the idempotency key", async () => {
  const app = mountChats();
  const failWith = async (text, files = []) => {
    app.write(text, { files });
    const request = await app.start();
    await request.fail();
    return request.body.idempotency_key;
  };
  const first = await failWith("Plan the week");
  assert.ok(first);
  assert.equal(await failWith("Plan the week"), first);
  const edited = await failWith("Plan the month");
  assert.notEqual(edited, first);
  const withFile = await failWith("Plan the month", [FILE]);
  assert.notEqual(withFile, edited);
  app.show({ sessionId: "s2" });
  assert.notEqual(await failWith("Plan the month", [FILE]), withFile, "another chat has its own key");
  app.show({ sessionId: "s1" });
  assert.equal(await failWith("Plan the month", [FILE]), withFile);
  app.close();
});

test("the container keeps attachments and edits per chat and clears neither on a switch", () => {
  assert.match(read("chat/useAppContainerState.ts"), /useScopedComposerDraft\(/);
  assert.match(read("chat/appContainerHookArgs.ts"), /setDraftAttachments: attachmentsStayWithTheirChat/);
  assert.doesNotMatch(read("chat/useAppContainerEffects.ts"), /setEditingMessage/);
});
