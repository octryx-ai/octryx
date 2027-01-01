// Run: node --import ./tests/unit/register-ts.mjs --test tests/unit/wsChat.test.mjs
// The chat and the active workspace: an open chat that belongs elsewhere says so, and unsent input (text, uploads,
// a failed send) never reaches the composer of another workspace.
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

const read = (relative) => fs.readFileSync(path.join(SRC, relative), "utf8");
const text = (node) => (typeof node === "string" ? node : (node.children ?? []).map(text).join(""));

function browser(search = "") {
  const store = new Map();
  const writes = [];
  return {
    store,
    writes,
    location: { search, href: `http://localhost/chat${search}` },
    history: { state: null, replaceState() {} },
    localStorage: {
      getItem: (key) => store.get(key) ?? null,
      setItem: (key, value) => { writes.push([key, value]); store.set(key, value); },
      removeItem: (key) => store.delete(key),
    },
    addEventListener() {},
    removeEventListener() {},
  };
}

const PROJECTS = [
  { id: "ws-team", name: "Example team", private: false },
  { id: "ws-own", name: "My space", private: true },
  { id: "ws-old", name: "Older entry" },
];

function renderNotice(session, activeId, projects = PROJECTS) {
  const window = browser(activeId ? `?workspace_id=${activeId}` : "");
  const { ChatWorkspaceContextNotice } = loadStubbed("chat/workspace/ChatWorkspaceContextNotice.tsx", [], { window });
  let view;
  act(() => {
    view = TestRenderer.create(createElement(ChatWorkspaceContextNotice, { selectedSession: session, projects, fallbackWorkspaceId: null }));
  });
  const nodes = view.root.findAll((node) => node.type === "div" && node.props["data-testid"] === "chat-workspace-context");
  const shown = nodes.length ? text(nodes[0]) : null;
  act(() => view.unmount());
  return shown;
}

test("a chat of another workspace names both contexts and says that it was not moved", () => {
  const shown = renderNotice({ id: "s1", projectId: "ws-team", projectName: "Example team" }, "ws-own");
  assert.match(shown, /This chat: Example team \(shared workspace\)/);
  assert.match(shown, /Active: My space \(private workspace\)/);
  assert.match(shown, /Sources and tools follow this chat/);
  assert.match(shown, /does not move it/);
});

test("a Global chat is named as such next to an active workspace", () => {
  const shown = renderNotice({ id: "s1", projectId: null, projectName: "No project" }, "ws-team");
  assert.match(shown, /This chat: Global \(no workspace\)/);
  assert.match(shown, /Active: Example team \(shared workspace\)/);
});

test("nothing is shown for the same workspace, a new chat, or a chat without scope metadata", () => {
  assert.equal(renderNotice({ id: "s1", projectId: "ws-team", projectName: "Example team" }, "ws-team"), null);
  assert.equal(renderNotice({ id: "s1", projectId: null, projectName: "No project" }, ""), null);
  assert.equal(renderNotice(null, "ws-team"), null);
  assert.equal(renderNotice({ id: "s1", projectName: "Example team" }, "ws-own"), null, "missing metadata is not Global");
});

test("private or shared is only claimed when the server says so", () => {
  const unlisted = renderNotice({ id: "s1", projectId: "ws-archived", projectName: "Archived team" }, "ws-old");
  assert.match(unlisted, /This chat: Archived team \(workspace\)/);
  assert.match(unlisted, /Active: Older entry \(workspace\)/);
  assert.doesNotMatch(unlisted, /shared|private/);
});

test("a workspace switch swaps the draft and never stores the old text under the new workspace", () => {
  const window = browser();
  window.store.set("octryx-chat-user-draft:u1:new:ws-own", "saved in my space");
  const { useComposerDraftLifecycle } = loadStubbed("chat/useComposerDraftLifecycle.ts", [], { window });
  const composer = {};
  function Probe({ projectId }) {
    const [value, setValue] = useState("");
    const [files, setFiles] = useState([]);
    Object.assign(composer, { value, setValue, files, setFiles });
    const [refs] = useState(() => ({ navigation: { current: "" }, textarea: { current: null }, setIndex() {} }));
    useComposerDraftLifecycle({
      userId: "u1", selectedSessionId: null, selectedProjectId: projectId, selectedRuntimeTargetId: "", selectedModeKey: "",
      composerValue: value, setComposerValue: setValue, setDraftAttachments: setFiles, setComposerHistoryIndex: refs.setIndex,
      composerNavigationDraftRef: refs.navigation, textareaRef: refs.textarea,
    });
    return null;
  }
  let view;
  act(() => { view = TestRenderer.create(createElement(Probe, { projectId: "ws-team" })); });
  act(() => { composer.setValue("for the team"); composer.setFiles([{ id: "f1" }]); });
  act(() => view.update(createElement(Probe, { projectId: "ws-own" })));
  assert.equal(composer.value, "saved in my space");
  assert.equal(composer.files.length, 0);
  assert.equal(window.writes.some(([key, value]) => key.includes(":ws-own:") && value === "for the team"), false);
  act(() => view.update(createElement(Probe, { projectId: "ws-team" })));
  assert.equal(composer.value, "for the team", "the draft stays with its own workspace");
  act(() => view.unmount());
});

test("draft ownership ends with the chat or workspace; send keys are kept per context", () => {
  const { composerDraftScope, useDraftOwnership, useScopedSendGuard } = loadStubbed("chat/composerDraftOwnership.ts", []);
  const seen = {};
  function Probe({ scope }) {
    seen.owns = useDraftOwnership(scope);
    seen.guard = useScopedSendGuard(scope);
    return null;
  }
  const team = composerDraftScope(null, "ws-team");
  let view;
  act(() => { view = TestRenderer.create(createElement(Probe, { scope: team })); });
  const { owns, guard } = seen;
  assert.equal(owns(), true);
  act(() => view.update(createElement(Probe, { scope: composerDraftScope(null, "ws-own") })));
  assert.equal(owns(), false);
  assert.equal(seen.owns(), true);
  assert.notEqual(seen.guard, guard, "a failed send's idempotency key is not reused in another workspace");
  act(() => view.update(createElement(Probe, { scope: team })));
  assert.equal(seen.guard, guard, "a retry in the same context keeps its key");
  assert.equal(composerDraftScope("s1", "ws-team"), composerDraftScope("s1", "ws-own"), "an open chat is its own context");
  act(() => view.unmount());
});

async function finishUpload(ownsDraft) {
  const { createComposerUploadHandlers } = loadStubbed("chat/useComposerInteractions.upload.ts", [], {
    FormData,
    fetch: async () => ({ ok: true, json: async () => ({ files: [{ path: "/a.txt", sizeBytes: 1 }] }) }),
  });
  let files = [];
  const errors = [];
  const busy = [];
  await createComposerUploadHandlers({
    uploadingAttachments: false, setUploadingAttachments: (value) => busy.push(value), setError: (value) => errors.push(value),
    selectedSessionId: null, setDraftAttachments: (update) => { files = update(files); }, fileInputRef: { current: null }, ownsDraft,
  }).uploadDraftFiles([new Blob(["a"])]);
  return { files, errors, busy };
}

test("an upload that finishes after the switch is not attached, and says so", async () => {
  const late = await finishUpload(() => false);
  assert.equal(late.files.length, 0);
  assert.match(late.errors.at(-1), /not attached/);
  assert.equal(late.busy.at(-1), false);
  const current = await finishUpload(() => true);
  assert.equal(current.files.length, 1);
  assert.equal(current.errors.at(-1), null);
});

async function failedSend(ownsDraft) {
  const window = browser();
  const posts = [];
  const { sendMessage } = loadStubbed("chat/messageSendActions.ts", [], { window }, {
    "/chatApiClient": { readJson: async (url) => { posts.push(url); throw new Error("Offline"); } },
    "/executionTarget": {
      readExecutionTarget: () => ({ kind: "server" }), executionTargetSendFields: () => ({}), adoptNewThreadTarget() {}, spendModelPick() {},
    },
    "/workflowProposalAnswer": { postProposalAnswer() {} },
  });
  const values = [];
  const ignore = () => {};
  await sendMessage({
    composerValue: "for the team", setComposerValue: (value) => values.push(value), draftAttachments: [], setDraftAttachments: ignore,
    editingMessage: null, setEditingMessage: ignore, selectedSession: null, selectedProjectId: "ws-team", selectedRuntimeTargetId: "",
    selectedThinkingLevel: "light", selectedAgentId: "", selectedWorkflowKey: "", routingOverridesEnabled: false, sending: false,
    setSending: ignore, setPendingPrompt: ignore, setError: ignore, setGenerateTaskResult: ignore, composerHistory: [],
    setComposerHistory: ignore, setComposerHistoryIndex: ignore, composerNavigationDraftRef: { current: "" },
    composerDraftKey: "draft:team", chatHistoryStorageKey: "history", applyState: ignore,
    sendGuard: { inFlight: false, draftKey: null }, ownsDraft,
  });
  assert.deepEqual(posts, ["/chat/api/send"]);
  return { values, stored: window.store.get("draft:team") };
}

test("a send that fails after the switch returns its text to its own draft, not to the new composer", async () => {
  const late = await failedSend(() => false);
  assert.deepEqual(late.values, [""]);
  assert.equal(late.stored, "for the team");
  const current = await failedSend(() => true);
  assert.deepEqual(current.values, ["", "for the team"]);
});

test("text, attachments and running uploads count as unsent input, and the shell reports them", () => {
  const { hasUnsentComposerInput } = loadStubbed("chat/composerDraftOwnership.ts", []);
  const empty = { composerValue: "  ", draftAttachments: [], uploadingAttachments: false };
  assert.equal(hasUnsentComposerInput(empty), false);
  assert.equal(hasUnsentComposerInput({ ...empty, composerValue: "text" }), false, "text is already stored per workspace");
  assert.equal(hasUnsentComposerInput({ ...empty, draftAttachments: [{ id: "f1" }] }), true);
  assert.equal(hasUnsentComposerInput({ ...empty, uploadingAttachments: true }), true);
  assert.match(read("chat/useAppContainerActions.ts"), /useWorkspaceDraft\(hasUnsentComposerInput\(args\)\)/);
  assert.match(read("chat/WorkspacePrimarySection.tsx"), /<ChatWorkspaceContextNotice/);
});
