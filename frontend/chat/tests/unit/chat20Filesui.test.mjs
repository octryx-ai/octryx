// Run: node --import ./tests/unit/register-ts.mjs --test tests/unit/chat20Filesui.test.mjs
import assert from "node:assert/strict";
import { test } from "node:test";
import { createElement } from "react";
import { act, load, noop, render, text } from "./renderGuardHarness.mjs";

const json = (value) => JSON.stringify(value);
const byClass = (root, name) => root.findAll((node) => typeof node.type === "string"
  && String(node.props.className ?? "").split(" ").includes(name));
const names = (root) => byClass(root, "chat20-files__name").map(text);

const file = (name, extra = {}) => ({
  path: `/ws/${name}`, relativePath: name, parentPath: "", name, kind: "file", depth: 0, mediaType: "text/plain",
  url: `/f/${name}`, ...extra,
});
const message = (id, role, createdAt, extra = {}) => ({ id, role, createdAt, content: "", toolEvents: [], ...extra });
const attached = (...paths) => `Check this\n\nAttached workspace files:\n${paths
  .map((path) => `- ${path.split("/").pop()} | path: ${path} (text/plain, 12 bytes)`).join("\n")}\nUse the files.`;

function panelProps(displayedFiles, overrides = {}) {
  return {
    displayedFiles, searchLoading: false, searchError: null, loweredQuery: "", bulkMode: false, selectedEntries: [],
    selectedPaths: [], selectedPreviewPath: "", childrenByParent: new Map([["", displayedFiles]]), expandedPaths: {},
    loadingDirectories: {}, onToggleSelection: noop, onToggleExpanded: noop, onSelectPreviewFile: noop,
    onOpenArtifact: noop, onRename: noop, onMove: noop, onDelete: noop, ...overrides,
  };
}

test("origins come from the attachment block of user messages and from tool artifacts", () => {
  const { collectFileOrigins } = load("chat/workspaceFileOrigins.ts");
  const origins = collectFileOrigins([
    message("m1", "user", "2026-01-01T10:00:00Z", { content: attached("/ws/in (1).txt"), authorName: "Sam" }),
    message("m2", "assistant", "2026-01-01T10:05:00Z", { content: attached("/ws/quoted.txt"), toolEvents: [
      { id: "e1", toolName: "write_file", createdAt: null, artifacts: [{ path: "/ws/out.txt" }, { path: "/ws/in (1).txt" }] }] }),
    message("m3", "user", "2026-01-01T10:06:00Z", { content: "- x | path: /ws/plain.txt (text/plain, 1 bytes)" }),
  ]);
  assert.equal(json([...origins.keys()]), json(["/ws/in (1).txt", "/ws/out.txt"]));
  assert.equal(json(origins.get("/ws/in (1).txt")),
    json({ kind: "input", messageId: "m1", label: "Sam", at: "2026-01-01T10:00:00Z" }));
  assert.equal(json(origins.get("/ws/out.txt")),
    json({ kind: "result", messageId: "m2", label: "Assistant answer", at: "2026-01-01T10:05:00Z" }));
});

test("attachments split into inputs and results, most recent first, and leave unknown files out", () => {
  const { splitAttachments } = load("chat/workspaceFileOrigins.ts");
  const input = { kind: "input", messageId: "m1", label: "User message", at: "2026-01-01T10:00:00Z" };
  const { inputs, results } = splitAttachments([
    file("undated.txt", { toolName: "write_file" }),
    file("old.txt", { toolName: "write_file", createdAt: "2026-01-01T09:00:00Z" }),
    file("new.txt", { toolName: "write_file", createdAt: "2026-01-01T12:00:00+01:00" }),
    file("in.txt", { origin: input, toolName: "read_file" }), file("source.ts"),
    file("folder", { kind: "directory", toolName: "write_file" }),
  ]);
  assert.equal(json(inputs.map((row) => row.name)), json(["in.txt"]));
  assert.equal(json(results.map((row) => row.name)), json(["new.txt", "old.txt", "undated.txt"]));
});

test("the panel lists results and inputs with type, origin and time, and keeps preview, open and the tree", async () => {
  const { WorkspaceFilesPanel } = load("chat/WorkspaceSidePanelFilesPanel.tsx");
  const calls = [];
  const files = [
    file("report.pdf", { toolName: "write_file", createdAt: "2026-01-01T11:00:00Z", sizeBytes: 2048 }),
    file("in.csv", { origin: { kind: "input", messageId: "m1", label: "Sam", at: "2026-01-01T10:00:00Z" } }),
    file("gone.txt", { toolName: "write_file", url: "" }),
  ];
  const props = panelProps(files, {
    selectedPreviewPath: "report.pdf", onSelectPreviewFile: (entry) => calls.push(["preview", entry.path]),
    onOpenArtifact: (artifact) => calls.push(["open", artifact.path]),
  });
  const view = await render(WorkspaceFilesPanel, props);
  const root = view.root;
  assert.equal(json(byClass(root, "fdy-list__title").map(text)), json(["Results", "Inputs"]));
  assert.equal(json(names(root)), json(["report.pdf", "gone.txt", "in.csv"]));
  assert.equal(json(byClass(root, "chat20-files__meta").map(text)), json(["PDF · 2.0 KB", "TXT", "CSV"]));
  assert.equal(json(byClass(root, "chat20-files__origin").map(text)), json(["write_file", "write_file", "Sam"]));
  assert.equal(json(root.findAllByType("time").map((node) => node.props.dateTime)),
    json(["2026-01-01T11:00:00Z", "2026-01-01T10:00:00Z"]), "a missing time is not invented");
  const buttons = byClass(root, "chat20-files__name");
  assert.equal(buttons[0].props["aria-current"], "true");
  assert.equal(buttons[1].props.disabled, true);
  act(() => buttons[2].props.onClick());
  act(() => root.findByProps({ "aria-label": "Open in.csv" }).props.onClick());
  assert.equal(json(calls), json([["preview", "/ws/in.csv"], ["open", "/ws/in.csv"]]));
  assert.equal(byClass(root, "workspace-sidepanel__tree-name").length, 3);
  act(() => view.update(createElement(WorkspaceFilesPanel, { ...props, bulkMode: true })));
  assert.equal(names(root).length, 0, "bulk selection works on the tree alone");
  assert.equal(root.findByProps({ "aria-label": "Select in.csv" }).props.type, "checkbox");
  act(() => view.unmount());
});

test("a long list shows five files until all are asked for", async () => {
  const { WorkspaceFilesPanel } = load("chat/WorkspaceSidePanelFilesPanel.tsx");
  const files = Array.from({ length: 7 }, (_, index) => file(`r${index}.txt`, { toolName: "write_file" }));
  const view = await render(WorkspaceFilesPanel, panelProps(files));
  assert.equal(names(view.root).length, 5);
  const more = byClass(view.root, "chat20-files__more")[0];
  assert.equal(text(more), "Show all 7 results");
  act(() => more.props.onClick());
  assert.equal(names(view.root).length, 7);
  assert.equal(byClass(view.root, "chat20-files__more")[0].props["aria-expanded"], true);
  act(() => view.unmount());
});

test("the lists take origins from their own workspace, also for search hits", async () => {
  const { useWorkspaceSidePanelLists } = load("chat/useWorkspaceSidePanelLists.ts");
  let lists;
  const Host = ({ workspace, query, hits }) => { lists = useWorkspaceSidePanelLists(workspace, query, hits, []); return null; };
  const origin = { kind: "input", messageId: "m1", label: "Sam", at: null };
  const first = { files: [file("a.txt")], changes: [], fileOrigins: new Map([["/ws/a.txt", origin]]) };
  const view = await render(Host, { workspace: first, query: "", hits: [] });
  assert.equal(lists.displayedFiles[0].origin.messageId, "m1");
  act(() => view.update(createElement(Host, { workspace: first, query: "a", hits: [file("a.txt")] })));
  assert.equal(lists.displayedFiles[0].origin.messageId, "m1");
  act(() => view.update(createElement(Host, { workspace: { files: [file("a.txt")], changes: [] }, query: "", hits: [] })));
  assert.equal(lists.displayedFiles[0].origin, undefined);
  act(() => view.unmount());
});

test("another workspace starts without the previous search, hits and folder state", async () => {
  const { useWorkspaceSidePanelState } = load("chat/useWorkspaceSidePanelLists.ts");
  let state;
  const Host = ({ root }) => { state = useWorkspaceSidePanelState(root); return null; };
  const view = await render(Host, { root: "/ws/one" });
  act(() => { state.setQuery("secret"); state.setSearchResults([file("secret.txt")]); state.setExpandedPaths({ src: false }); });
  act(() => view.update(createElement(Host, { root: "/ws/one" })));
  assert.equal(state.query, "secret");
  act(() => view.update(createElement(Host, { root: "/ws/two" })));
  assert.equal(json([state.query, state.searchResults, state.expandedPaths]), json(["", [], {}]));
  act(() => view.unmount());
});

test("the search field and the bulk switch tell assistive technology what they are", async () => {
  const { WorkspaceSidePanelControls } = load("chat/workspaceSidePanelPanels.tsx");
  const view = await render(WorkspaceSidePanelControls, {
    activeTab: "files", onChangeTab: noop, bulkMode: true, onToggleBulkMode: noop, query: "", onQueryChange: noop,
    fileCount: 1, changeCount: 0,
  });
  assert.equal(view.root.findByType("input").props["aria-label"], "Search files");
  assert.equal(byClass(view.root, "workspace-sidepanel__bulk-toggle")[0].props["aria-pressed"], true);
  act(() => view.unmount());
});
