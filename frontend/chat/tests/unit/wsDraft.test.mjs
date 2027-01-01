// Run: node --import ./tests/unit/register-ts.mjs --test tests/unit/wsDraft.test.mjs
// Unsent text and prompt history: kept when only the model or mode changes, and never shown to another user of the browser.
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

const PREFILL_KEY = "octryx.composer.prefill.v2:user-a";

function browser(entries = {}) {
  const store = new Map(Object.entries(entries));
  const reads = [];
  const localStorage = {
    get length() { return store.size; },
    key: (index) => [...store.keys()][index] ?? null,
    getItem: (key) => { reads.push(key); return store.get(key) ?? null; },
    setItem: (key, value) => store.set(key, String(value)),
    removeItem: (key) => store.delete(key),
  };
  return { store, reads, localStorage };
}

function mountComposer(window, initial) {
  const { useComposerDraftLifecycle } = loadStubbed("chat/useComposerDraftLifecycle.ts", [], { window });
  const composer = {};
  let props = { userId: "user-a", sessionId: null, projectId: "ws-1", runtime: "", mode: "diagnosis", ...initial };
  function Probe({ userId, sessionId, projectId, runtime, mode }) {
    const [value, setValue] = useState("");
    const [files, setFiles] = useState([]);
    const [refs] = useState(() => ({ navigation: { current: "" }, textarea: { current: null }, setIndex() {} }));
    const { composerDraftKey } = useComposerDraftLifecycle({
      userId, selectedSessionId: sessionId, selectedProjectId: projectId, selectedRuntimeTargetId: runtime,
      selectedModeKey: mode, composerValue: value, setComposerValue: setValue, setDraftAttachments: setFiles,
      setComposerHistoryIndex: refs.setIndex, composerNavigationDraftRef: refs.navigation, textareaRef: refs.textarea,
    });
    Object.assign(composer, { value, setValue, files, setFiles, key: composerDraftKey });
    return null;
  }
  let view;
  act(() => { view = TestRenderer.create(createElement(Probe, props)); });
  composer.show = (next) => {
    props = { ...props, ...next };
    act(() => view.update(createElement(Probe, props)));
  };
  composer.type = (value, files = []) => act(() => { composer.setValue(value); composer.setFiles(files); });
  composer.close = () => act(() => view.unmount());
  return composer;
}

test("changing the model or the mode in a new chat keeps the text and the attachments", () => {
  const composer = mountComposer(browser());
  composer.type("half a question", [{ id: "f1" }]);
  const { key } = composer;
  composer.show({ runtime: "model-2" });
  composer.show({ mode: "planning" });
  assert.equal(composer.value, "half a question");
  assert.equal(composer.files.length, 1);
  assert.equal(composer.key, key);
  composer.close();
});

test("another workspace or chat has its own text and no carried-over attachments", () => {
  const composer = mountComposer(browser());
  composer.type("for the first", [{ id: "f1" }]);
  composer.show({ projectId: "ws-2" });
  assert.equal(composer.value, "");
  assert.equal(composer.files.length, 0);
  composer.show({ sessionId: "s1" });
  composer.type("in the chat", [{ id: "f2" }]);
  composer.show({ projectId: "ws-1" });
  assert.equal(composer.value, "in the chat", "an open chat keeps its input whatever workspace is active");
  assert.equal(composer.files.length, 1);
  composer.show({ sessionId: null });
  assert.equal(composer.value, "for the first");
  composer.close();
});

test("a second user of the browser sees neither text nor attachments of the first", () => {
  const window = browser();
  const composer = mountComposer(window);
  for (const place of [{ projectId: "ws-1" }, { projectId: "" }, { sessionId: "s1" }]) {
    composer.show({ userId: "user-a", sessionId: null, ...place });
    composer.type("private text", [{ id: "f1" }]);
    composer.show({ userId: "user-b" });
    assert.equal(composer.value, "");
    assert.equal(composer.files.length, 0);
    composer.show({ userId: "user-a" });
    assert.equal(composer.value, "private text");
  }
  const leaked = [...window.store].filter(([key, value]) => key.includes("user-b") && value === "private text");
  assert.deepEqual(leaked, []);
  composer.close();
});

test("nothing is read, stored or deleted before the user is known", () => {
  const prefill = JSON.stringify({ projectId: "ws-1", text: "handed over", at: Date.now() });
  const window = browser({ [PREFILL_KEY]: prefill, "octryx-chat-draft:s1": "old" });
  const composer = mountComposer(window, { userId: null });
  assert.deepEqual(window.reads, []);
  assert.equal(window.store.size, 2);
  composer.show({ userId: "user-a" });
  assert.equal(composer.value, "handed over", "the hand-off waits for the user");
  composer.show({ runtime: "model-2" });
  assert.equal(composer.value, "handed over");
  composer.close();
});

test("old unscoped drafts and history stay untouched and are never shown", () => {
  const window = browser({
    "octryx-chat-draft:s1": "old chat text",
    "octryx-chat-draft:new:ws-1:auto:diagnosis": "old text",
    "octryx-chat-draft:new:global:model-2:planning": "old global text",
    "octryx-chat-composer-history": '["old prompt"]',
    "octryx-chat-theme": "light",
  });
  const composer = mountComposer(window);
  assert.equal(composer.value, "");
  composer.type("new text");
  const old = [...window.store.keys()].filter((key) => key.startsWith("octryx-chat-draft:") || key === "octryx-chat-composer-history");
  assert.equal(old.length, 4);
  assert.equal(window.store.get("octryx-chat-draft:s1"), "old chat text");
  assert.equal(window.store.get("octryx-chat-theme"), "light");
  composer.close();
  const reopened = mountComposer(window);
  assert.equal(reopened.value, "new text", "a scoped draft survives the next visit");
  reopened.close();
});

test("prompt history waits for the user and changes with the user", () => {
  const window = browser({
    "octryx-chat-composer-history": '["unscoped"]',
    "octryx-chat-composer-history:user-a": '["from a"]',
    "octryx-chat-composer-history:user-c": "not json",
  });
  const { useComposerHistory } = loadStubbed("chat/useComposerHistory.ts", [], { window });
  const seen = {};
  const renders = [];
  function Probe({ userId }) {
    Object.assign(seen, useComposerHistory(userId));
    renders.push([userId, [...seen.composerHistory]]);
    return null;
  }
  let view;
  act(() => { view = TestRenderer.create(createElement(Probe, { userId: undefined })); });
  assert.equal(seen.composerHistory.length, 0);
  assert.deepEqual(window.reads, []);
  act(() => view.update(createElement(Probe, { userId: "user-a" })));
  assert.deepEqual([...seen.composerHistory], ["from a"]);
  const setForA = seen.setComposerHistory;
  act(() => setForA(["newer", "from a"]));
  assert.deepEqual([...seen.composerHistory], ["newer", "from a"]);
  act(() => view.update(createElement(Probe, { userId: "user-b" })));
  act(() => setForA(["late from a"]));
  assert.equal(seen.chatHistoryStorageKey, "octryx-chat-composer-history:user-b");
  assert.ok(renders.filter(([userId]) => userId === "user-b").every(([, entries]) => entries.length === 0),
    "not even one render shows the previous user's prompts");
  act(() => view.update(createElement(Probe, { userId: "user-c" })));
  assert.equal(seen.composerHistory.length, 0);
  act(() => view.unmount());
});

test("the app hands the signed-in user to the drafts and the history, and sends store under that user's key", () => {
  const read = (relative) => fs.readFileSync(path.join(SRC, relative), "utf8");
  assert.match(read("chat/useAppContainerData.ts"), /userId: chatState\?\.currentUser\?\.id \?\? null/);
  assert.match(read("chat/useAppContainerState.ts"), /useComposerHistory\(userId\)/);
  assert.match(read("chat/useAppContainerState.ts"), /useComposerState\(routing\.chatState\?\.currentUser\?\.id\)/);
  const { appContainerActionArgs } = loadStubbed("chat/appContainerHookArgs.ts", []);
  const args = appContainerActionArgs({
    state: { chatHistoryStorageKey: "history:user-a", sendSetters: {} }, data: {}, workflowSelection: {}, newChatProjectId: "",
  });
  assert.equal(args.chatHistoryStorageKey, "history:user-a");
});
