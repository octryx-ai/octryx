// Run: node --import ./tests/unit/register-ts.mjs --test tests/unit/composerEditDraft.test.mjs
// Editing or reusing an earlier message never loses the unsent text, and an open edit is still that edit after a page load.
import assert from "node:assert/strict";
import { test } from "node:test";
import { createElement, useState } from "react";
import TestRenderer from "react-test-renderer";
import { RUN_OFFERED_WORKFLOW } from "../../src/chat/run/workflowDecisionSend.ts";
import { loadStubbed } from "./adminGuardStubLoader.mjs";

const { act } = TestRenderer;
globalThis.IS_REACT_ACT_ENVIRONMENT = true;
const ignore = () => {};
const DRAFT = "A long unsent message";
const TEXT_KEY = "octryx-chat-user-draft:u1:session:s1";
const EDIT_KEY = "octryx-chat-user-edit:u1|session:s1";

// One page load of the real draft, edit and send code; pages opened with the same `store` share the browser's storage.
function openPage(store, { confirms = true, ...first } = {}) {
  const asked = [];
  const requests = [];
  const window = {
    location: { search: "?session_id=s1" },
    confirm: (question) => { asked.push(question); return confirms; },
    localStorage: {
      getItem: (key) => store.get(key) ?? null, setItem: (key, value) => store.set(key, value), removeItem: (key) => store.delete(key),
    },
  };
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
  const { composerDraftScope, useDraftOwnership, useScopedSendGuard } = load("chat/composerDraftOwnership.ts");
  const { useComposerDraftLifecycle } = load("chat/useComposerDraftLifecycle.ts");
  const { createComposerInteractionHandlers } = load("chat/useComposerInteractions.handlers.ts");
  const { useMessageSend } = load("chat/useMessageSend.ts");
  const { createSessionRetryHandlers } = load("chat/useSessionActions.retry.ts");
  const page = { asked, requests };

  function Probe({ userId, sessionId }) {
    const scope = composerDraftScope(sessionId, "ws-a");
    const draft = useScopedComposerDraft(userId, scope);
    const sendGuard = useScopedSendGuard(scope);
    const ownsDraft = useDraftOwnership(scope);
    const [value, setValue] = useState("");
    const [refs] = useState(() => ({ navigation: { current: "" }, textarea: { current: null } }));
    const { composerDraftKey } = useComposerDraftLifecycle({
      userId, selectedSessionId: sessionId, selectedProjectId: "ws-a", selectedRuntimeTargetId: "", selectedModeKey: "",
      composerValue: value, setComposerValue: setValue, setDraftAttachments: ignore, setComposerHistoryIndex: ignore,
      composerNavigationDraftRef: refs.navigation, textareaRef: refs.textarea,
    });
    const shared = { ...draft, composerValue: value, setComposerValue: setValue, composerDraftKey, ownsDraft };
    Object.assign(page, { value, setValue, edit: draft.editingMessage });
    page.handlers = createComposerInteractionHandlers({ ...shared, textareaRef: refs.textarea });
    const sendArgs = {
      ...shared, sendGuard, selectedSession: { id: sessionId }, selectedProjectId: "ws-a", selectedRuntimeTargetId: "",
      selectedThinkingLevel: "light", selectedAgentId: "", selectedWorkflowKey: "", routingOverridesEnabled: false, sending: false,
      setSending: ignore, setPendingPrompt: ignore, setError: (error) => { page.error = error; }, setGenerateTaskResult: ignore, composerHistory: [],
      setComposerHistory: ignore, setComposerHistoryIndex: ignore, composerNavigationDraftRef: refs.navigation,
      chatHistoryStorageKey: "history", applyState: ignore, refreshThreadList: ignore,
    };
    const { handleSend, handleWorkflowDecision } = useMessageSend(sendArgs);
    page.actions = { handleSend, handleWorkflowDecision, ...createSessionRetryHandlers({ ...sendArgs, handleSend }) };
    return null;
  }

  let props = { userId: "u1", sessionId: "s1", ...first };
  let view;
  act(() => { view = TestRenderer.create(createElement(Probe, props)); });
  page.show = (next) => {
    props = { ...props, ...next };
    window.location.search = `?session_id=${props.sessionId}`;
    act(() => view.update(createElement(Probe, props)));
  };
  page.write = (value) => act(() => page.setValue(value));
  page.startEdit = (id = "m1", content = "First version") => act(() => page.handlers.handleEditMessage(id, content));
  page.cancel = () => act(() => page.handlers.handleCancelEditMessage());
  page.reuse = (content) => {
    let result;
    act(() => { result = page.handlers.handleReuseMessage(content); });
    return result;
  };
  page.send = async (start = (actions) => actions.handleSend()) => {
    let done;
    await act(async () => { done = start(page.actions); });
    const request = requests.at(-1);
    const finish = (settle) => act(async () => { settle(); await done; });
    return {
      ...request,
      succeed: () => finish(() => request.resolve({ selectedSession: { id: "s1" } })),
      fail: () => finish(() => request.reject(new Error("Offline"))),
    };
  };
  page.close = () => act(() => view.unmount());
  return page;
}

test("cancelling an edit brings the unsent text back, also after editing a second message", () => {
  const store = new Map();
  const page = openPage(store);
  page.write(DRAFT);
  page.startEdit();
  assert.equal(page.value, "First version");
  page.startEdit("m2", "Another message");
  assert.equal(page.edit.id, "m2");
  page.cancel();
  assert.equal(page.edit, null);
  assert.equal(page.value, DRAFT);
  assert.equal(store.get(TEXT_KEY), DRAFT);
  assert.equal(store.has(EDIT_KEY), false);
  page.close();
});

test("an open edit is still that edit after a page load, and the unsent text returns once it is sent", async () => {
  const store = new Map();
  const before = openPage(store);
  before.write(DRAFT);
  before.startEdit();
  before.write("Second version");
  before.close();

  const page = openPage(store);
  assert.equal(page.edit.id, "m1");
  assert.equal(page.value, "Second version");
  const failed = await page.send();
  assert.equal(failed.url, "/chat/api/sessions/s1/messages/m1/rerun");
  await failed.fail();
  assert.equal(page.edit.id, "m1");
  assert.equal(page.value, "Second version");
  const sent = await page.send();
  assert.equal(sent.url, "/chat/api/sessions/s1/messages/m1/rerun");
  assert.equal(sent.body.prompt, "Second version");
  await sent.succeed();
  assert.equal(page.edit, null);
  assert.equal(page.value, DRAFT);
  page.close();

  const after = openPage(store);
  assert.equal(after.edit, null);
  assert.equal(after.value, DRAFT);
  const next = await after.send();
  assert.equal(next.url, "/chat/api/send", "the unsent text is a new message again");
  await next.succeed();
  after.close();
});

test("an edit restored after a page load can be cancelled", () => {
  const store = new Map();
  const before = openPage(store);
  before.write(DRAFT);
  before.startEdit();
  before.close();
  const page = openPage(store);
  page.cancel();
  assert.equal(page.value, DRAFT);
  page.close();
  const after = openPage(store);
  assert.equal(after.edit, null);
  after.close();
});

test("an edit sent while another chat is shown gives the unsent text back to its own chat", async () => {
  const page = openPage(new Map());
  page.write(DRAFT);
  page.startEdit();
  const request = await page.send();
  page.show({ sessionId: "s2" });
  page.write("Other chat");
  await request.succeed();
  assert.equal(page.value, "Other chat");
  page.show({ sessionId: "s1" });
  assert.equal(page.edit, null);
  assert.equal(page.value, DRAFT);
  page.close();
});

test("text written while the edit was being sent is not replaced", async () => {
  const page = openPage(new Map());
  page.write(DRAFT);
  page.startEdit();
  const request = await page.send();
  page.write("Newer words");
  await request.succeed();
  assert.equal(page.value, "Newer words");
  page.close();
});

const RERUN = "/chat/api/sessions/s1";
for (const [name, start, url] of [
  ["retrying the preceding prompt", (actions) => actions.handleRetryPrompt("Again"), "/chat/api/send"],
  ["retrying an answer", (actions) => actions.handleRetryFromMessage("m2", "Again"), `${RERUN}/messages/m2/rerun`],
  ["retrying a tool step", (actions) => actions.handleRetryFromToolEvent("t1", "Again"), `${RERUN}/tool-calls/t1/rerun`],
  ["retrying an approval", (actions) => actions.handleRetryFromApproval("a1", "Again"), `${RERUN}/approvals/a1/rerun`],
  ["retrying a change preview", (actions) => actions.handleRetryFromChangePreview("p1", "Again"), `${RERUN}/change-previews/p1/rerun`],
  ["a workflow choice", (actions) => actions.handleWorkflowDecision({ decisionKey: "scope", value: "all", label: "All" }), "/chat/api/send"],
  ["an offered workflow", (actions) => actions.handleWorkflowDecision(
    { decisionKey: "offer", value: RUN_OFFERED_WORKFLOW, label: "Run", workflowKey: "w1", prompt: "Again" }), "/chat/api/send"],
]) {
  if (url.endsWith("/rerun")) {
    test(`${name} cannot rewind past an open edit`, async () => {
      const page = openPage(new Map());
      page.write(DRAFT);
      page.startEdit("m3");
      page.write("Second version");
      const blocked = await page.send(start);
      assert.equal(blocked.url, undefined);
      assert.match(page.error, /finish or cancel/i);
      assert.equal(page.edit.id, "m3");
      assert.equal(page.value, "Second version");
      page.cancel();
      assert.equal(page.value, DRAFT);
      const retry = await page.send(start);
      assert.equal(retry.url, url);
      await retry.succeed();
      assert.equal(page.value, DRAFT);
      page.close();
    });
    continue;
  }
  for (const outcome of ["succeed", "fail"]) {
    test(`${name} during an edit keeps the edit and the unsent text (${outcome})`, async () => {
      const store = new Map();
      const before = openPage(store);
      before.write(DRAFT);
      before.startEdit();
      before.write("Second version");
      const request = await before.send(start);
      assert.equal(request.url, url);
      await request[outcome]();
      assert.equal(before.edit.id, "m1");
      assert.equal(before.value, "Second version");
      before.close();

      const page = openPage(store);
      assert.equal(page.edit.id, "m1", "the edit is still stored");
      const edit = await page.send();
      assert.equal(edit.url, `${RERUN}/messages/m1/rerun`, "the edited text is not a new message");
      await edit.fail();
      page.cancel();
      assert.equal(page.edit, null);
      assert.equal(page.value, DRAFT);
      page.close();
    });
  }
}

test("a stored edit belongs to its person and chat, and an unreadable one opens nothing", () => {
  const store = new Map();
  const page = openPage(store);
  page.startEdit();
  page.close();
  for (const other of [{ userId: "u2" }, { userId: null }, { sessionId: "s2" }]) {
    const elsewhere = openPage(store, other);
    assert.equal(elsewhere.edit, null);
    elsewhere.close();
  }
  assert.ok(store.has(EDIT_KEY), "nobody else removes it");
  for (const broken of ["{", "7", "null", '{"id":1,"content":"x"}']) {
    store.set(EDIT_KEY, broken);
    const reopened = openPage(store);
    assert.equal(reopened.edit, null);
    reopened.close();
  }
});

test("reusing a message asks before it replaces unsent text, in the chosen language", () => {
  const kept = openPage(new Map(), { confirms: false });
  kept.write(DRAFT);
  assert.equal(kept.reuse("Earlier message"), false);
  assert.equal(kept.value, DRAFT);
  assert.match(kept.asked[0], /Replace the unsent text/);
  kept.close();

  const replaced = openPage(new Map([["octryx.locale", "de"]]));
  assert.equal(replaced.reuse("Earlier message"), true);
  assert.equal(replaced.asked.length, 0, "nothing to lose, nothing to ask");
  replaced.write(DRAFT);
  assert.equal(replaced.reuse("Earlier message"), true);
  assert.equal(replaced.value, "Earlier message");
  assert.match(replaced.asked[0], /ersetzen/);
  replaced.close();
});

test("a message is marked as reused only when it was", () => {
  const { messageBubbleActions } = loadStubbed("chat/messageBubbleState.ts", [], { window: { setTimeout: ignore } });
  for (const [answer, expected] of [[false, []], [true, [true]]]) {
    const marks = [];
    messageBubbleActions({ message: { id: "m1", content: "Hi" }, onReuseMessage: () => answer }, { setReused: (value) => marks.push(value) })
      .reuseMessage();
    assert.deepEqual(marks, expected);
  }
});
