// Run: node --import ./tests/unit/register-ts.mjs --test tests/unit/chat20fixfiles.test.mjs
import assert from "node:assert/strict";
import { test } from "node:test";
import { useState } from "react";
import { act, flush, load, noop, render, text } from "./renderGuardHarness.mjs";

const json = (value) => JSON.stringify(value);
const byClass = (root, name) => root.findAll((node) => typeof node.type === "string"
  && String(node.props.className ?? "").split(" ").includes(name));
const file = (name, extra = {}) => ({
  path: `/ws/${name}`, relativePath: name, parentPath: "", name, kind: "file", depth: 0, mediaType: "text/plain",
  url: `/f/${name}`, ...extra,
});
const workspace = (...names) => ({
  rootLabel: "Working Files", rootPath: "/ws", isTemporary: true, files: names.map((name) => file(name)), changes: [],
});
const chat = (id, selectedWorkspace = null) => ({ selectedSession: { id }, selectedMessages: [], selectedWorkspace });
const fileNames = (state) => (state.selectedWorkspace?.files ?? []).map((entry) => entry.name);

const artifact = (name) => ({ name, path: `/ws/${name}`, mediaType: "text/plain", url: `/f/${name}` });
const answer = (id, ...names) => ({
  id, role: "assistant", content: "", createdAt: "2026-01-01T10:05:00Z",
  toolEvents: [{ id: `${id}-e`, toolName: "read_file", createdAt: "2026-01-01T10:04:00Z", artifacts: names.map(artifact) }],
});
const prompt = (id, name) => ({
  id, role: "user", authorName: "Sam", createdAt: "2026-01-01T10:00:00Z", toolEvents: [],
  content: `Check this\n\nAttached workspace files:\n- ${name} | path: /ws/${name} (text/plain, 12 bytes)`,
});

// Holds every request until the test answers it, and mounts the actions on a chat state the test can switch.
async function mountActions(initial) {
  const { useWorkspaceActions } = load("chat/useWorkspaceActions.ts");
  const requests = [];
  const readJson = (url) => new Promise((resolve, reject) => { requests.push({ url, resolve, reject }); });
  const seen = {};
  const Host = () => {
    const [chatState, setChatState] = useState(initial);
    seen.state = chatState;
    seen.setState = setChatState;
    seen.actions = useWorkspaceActions({
      selectedSessionId: chatState.selectedSession?.id ?? null, chatState, setChatState, setError: noop, readJson,
    });
    return null;
  };
  const view = await render(Host, {});
  const settle = async (part, how, value) => {
    const index = requests.findIndex((request) => request.url.includes(part));
    assert.notEqual(index, -1, `a request for ${part} is open`);
    requests.splice(index, 1)[0][how](value);
    await flush();
  };
  return { seen, view, settle };
}

test("a workspace read that answers after a switch does not reach the other chat", async () => {
  const { seen, view, settle } = await mountActions(chat("a"));
  act(() => seen.setState(chat("b")));
  await settle("/sessions/b/workspace", "resolve", workspace("b.txt"));
  await settle("/sessions/a/workspace", "resolve", workspace("a.txt"));
  assert.equal(json(fileNames(seen.state)), json(["b.txt"]));
  act(() => view.unmount());
});

test("the refresh after a file change does not reach the other chat, and still works in its own", async () => {
  const { seen, view, settle } = await mountActions(chat("a"));
  await settle("/sessions/a/workspace", "resolve", workspace("a.txt"));
  act(() => { void seen.actions.handleRenameWorkspacePath("a.txt", "own.txt"); });
  await settle("/sessions/a/workspace/rename", "resolve", {});
  await settle("/sessions/a/workspace", "resolve", workspace("own.txt"));
  assert.equal(json(fileNames(seen.state)), json(["own.txt"]));
  act(() => { void seen.actions.handleDeleteWorkspacePaths(["own.txt"]); });
  act(() => seen.setState(chat("b")));
  await settle("/sessions/b/workspace", "resolve", workspace("b.txt"));
  await settle("/sessions/a/workspace/delete", "resolve", {});
  await settle("/sessions/a/workspace", "resolve", workspace("late.txt"));
  assert.equal(json(fileNames(seen.state)), json(["b.txt"]));
  act(() => view.unmount());
});

test("files carried over by a switch are dropped, also when the new chat's read fails", async () => {
  const { seen, view, settle } = await mountActions(chat("a", workspace("a.txt")));
  assert.equal(json(fileNames(seen.state)), json(["a.txt"]), "the first chat keeps the files it was loaded with");
  act(() => seen.setState((current) => ({ ...current, selectedSession: { id: "b" } })));
  assert.equal(json(fileNames(seen.state)), json([]));
  await settle("/sessions/b/workspace", "reject", new Error("offline"));
  assert.equal(json(fileNames(seen.state)), json([]));
  act(() => view.unmount());
});

test("files the new chat brings along stay on a switch", async () => {
  const { seen, view } = await mountActions(chat("a", workspace("a.txt")));
  act(() => seen.setState(chat("b", workspace("b.txt"))));
  assert.equal(json(fileNames(seen.state)), json(["b.txt"]));
  act(() => view.unmount());
});

test("the effective workspace carries origins: an attached file a tool returns stays an input", () => {
  const { buildEffectiveWorkspace } = load("chat/appDerivedDataHelpers.ts");
  const { splitAttachments, withFileOrigins } = load("chat/workspaceFileOrigins.ts");
  const result = buildEffectiveWorkspace([prompt("m1", "in.txt"), answer("m2", "in.txt", "out.txt")], [], null);
  const { inputs, results, unknown } = splitAttachments(withFileOrigins(result.files, result.fileOrigins));
  assert.equal(json(inputs.map((row) => [row.name, row.origin.label])), json([["in.txt", "Sam"]]));
  assert.equal(json(results.map((row) => [row.name, row.origin.label])), json([["out.txt", "Assistant answer"]]));
  assert.equal(unknown.length, 0);
});

test("the app's derived data marks origins unknown until the older messages are loaded", async () => {
  const { useAppDerivedData } = load("chat/useAppDerivedData.ts");
  let derived;
  const approvals = [];
  const Host = ({ chatState }) => {
    derived = useAppDerivedData({
      chatState, threadSearchQuery: "", pendingPrompt: null, selectedSessionIsRunning: false,
      streamActivityMessage: null, selectedApprovals: approvals, selectedWorkspace: null,
    });
    return null;
  };
  const origin = (name) => derived.effectiveWorkspace.fileOrigins.get(`/ws/${name}`);
  const recent = [prompt("m3", "new.txt"), answer("m4", "in.txt", "new.txt")];
  const partial = await render(Host, { chatState: { selectedMessages: recent, selectedMessagesHasMore: true } });
  assert.equal(origin("in.txt").kind, "unknown");
  assert.doesNotMatch(origin("in.txt").label, /Assistant answer/);
  assert.equal(origin("new.txt").kind, "input", "an attachment in the loaded messages is known");
  act(() => partial.unmount());
  const all = [prompt("m1", "in.txt"), ...recent];
  const complete = await render(Host, { chatState: { selectedMessages: all, selectedMessagesHasMore: false } });
  assert.equal(origin("in.txt").kind, "input");
  assert.equal(origin("in.txt").messageId, "m1");
  act(() => complete.unmount());
});

test("files of unknown origin have their own list and are not called results", async () => {
  const { buildEffectiveWorkspace } = load("chat/appDerivedDataHelpers.ts");
  const { withFileOrigins } = load("chat/workspaceFileOrigins.ts");
  const { WorkspaceAttachmentLists } = load("chat/WorkspaceAttachmentLists.tsx");
  const result = buildEffectiveWorkspace([answer("m2", "in.txt")], [], null, true);
  const view = await render(WorkspaceAttachmentLists, {
    files: withFileOrigins(result.files, result.fileOrigins), selectedPreviewPath: "",
    onSelectPreviewFile: noop, onOpenArtifact: noop,
  });
  assert.equal(json(byClass(view.root, "fdy-list__title").map(text)), json(["Files of unknown origin"]));
  assert.equal(json(byClass(view.root, "chat20-files__origin").map(text)), json(["Unknown (older messages not loaded)"]));
  act(() => view.unmount());
});
