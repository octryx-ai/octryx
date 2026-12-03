// Work › Flows › Edit: the model keeps the line of blocks in order and reads the server's kinds and options; the
// editor shows the line from Start to Done, edits it and saves then publishes. Requests are stubs.
import assert from "node:assert/strict";
import { test } from "node:test";
import { act, flush, load, render, text } from "./renderGuardHarness.mjs";
import {
  addBlock, canAdd, missingInputs, moveBlock, optionsUrl, queryFor, readEditor, readKinds, readOptions, removeBlock,
  shownOptions,
} from "../../src/chat/work/flows/flowEditorModel.ts";

const KINDS = { kinds: [
  { kind: "gather", title: "Read from a source", max_count: 8, produces: ["gathered_items"], consumes: [],
    fields: [{ name: "source", label: "Source", kind: "choice", options_path: "/api/v1/team-flows/sources?workspace_id={workspace_id}" },
      { name: "query", label: "What to read", kind: "query", required: false }] },
  { kind: "compose", title: "Write a brief", max_count: 1, consumes: ["gathered_items"], produces: ["composed_brief"],
    fields: [{ name: "instruction", label: "What to write", kind: "text" }] },
  { kind: "approval", title: "Ask before going on", max_count: 1, consumes: ["composed_brief"], produces: [], fields: [] },
] };
const LINE = [{ id: "a", kind: "gather", source: "jira", query: { since: "-24h" } }, { id: "compose", kind: "compose", instruction: "Write." }];

test("a brief needs a read source or the team trends before it, named by the blocks to add", () => {
  const kinds = readKinds({ kinds: [
    { kind: "gather", title: "Read from a source", produces: ["gathered_items"], consumes: [], fields: [] },
    { kind: "team_trends", title: "Team trends", produces: ["team_trends"], consumes: [], fields: [] },
    { kind: "compose", title: "Write a brief", consumes: [], consumes_any: ["gathered_items", "team_trends"],
      produces: ["composed_brief"], fields: [] },
  ] });
  assert.deepEqual(missingInputs(kinds, [{ kind: "team_trends" }, { kind: "compose" }]), {});
  assert.deepEqual(missingInputs(kinds, [{ kind: "compose" }, { kind: "team_trends" }]),
    { 0: ["'Read from a source' or 'Team trends'"] });
});

test("the model adds within each kind's limit, reorders, removes and names what a block lacks", () => {
  const kinds = readKinds(KINDS);
  assert.deepEqual(kinds.map((kind) => [kind.kind, kind.maxCount, kind.fields.length]), [["gather", 8, 2], ["compose", 1, 1], ["approval", 1, 0]]);
  assert.equal(canAdd(kinds, LINE, "compose"), false);
  assert.deepEqual(addBlock(kinds, LINE, "approval").at(-1), { kind: "approval" });
  assert.deepEqual(addBlock(kinds, [], "gather")[0], { kind: "gather", source: "", query: { since: "-24h" } });
  const swapped = moveBlock(LINE, 1, -1);
  assert.deepEqual(swapped.map((block) => block.kind), ["compose", "gather"]);
  assert.deepEqual(missingInputs(kinds, swapped), { 0: ["'Read from a source'"] });
  assert.deepEqual(moveBlock(LINE, 0, -1), LINE);
  assert.deepEqual(removeBlock(LINE, 0).map((block) => block.kind), ["compose"]);
  assert.deepEqual(readOptions({ sources: [{ key: "jira", title: "Jira" }, { key: "jsm", bound: false }, { key: "x", available: false }] }),
    [{ value: "jira", label: "Jira", onChangeOnly: false }]);
  assert.deepEqual(readOptions({ targets: [{ id: "t1", name: "Team channel" }] }),
    [{ value: "t1", label: "Team channel", onChangeOnly: false }]);
  assert.equal(optionsUrl("/x?workspace_id={workspace_id}", "w 1"), "/x?workspace_id=w%201");
  assert.equal(readEditor({ blocks: null, editable: false }).blocks, null);
});

function stubbedApi(answers) {
  const calls = [];
  const readJson = async (path, init) => {
    calls.push([path, init?.method ?? "GET", init?.body ?? null]);
    const answer = answers[`${init?.method ?? "GET"} ${path.split("?")[0]}`];
    if (answer instanceof Error) throw answer;
    return answer ?? {};
  };
  return { calls, chatApiClient: { readJson } };
}

test("the editor shows the line, reorders it, saves the draft and publishes it", async () => {
  const { calls, chatApiClient } = stubbedApi({
    "GET /api/v1/team-flows/f1/editor": { ...KINDS, may_change: true, editable: true, blocks: LINE, draft: null },
    "GET /api/v1/team-flows/sources": { sources: [{ key: "jira", title: "Jira", bound: true }] },
    "PUT /api/v1/team-flows/f1/draft": {}, "POST /api/v1/team-flows/f1/publish": { state: "awaiting_review" } });
  const { FlowEditor } = load("chat/work/flows/FlowEditor.tsx", { chatApiClient });
  let done = 0;
  const view = await render(FlowEditor, { flowId: "f1", workspaceId: "w1", onDone: () => { done += 1; } });
  await flush();
  assert.match(text(view.root.findByProps({ "data-testid": "flow-editor" })), /Start.*Read from a source.*Write a brief.*Done/s);
  const [gather] = view.root.findAllByProps({ "data-testid": "flow-editor-block" });
  await act(async () => gather.findByProps({ children: "Move down" }).props.onClick());
  assert.match(text(view.root.findAllByProps({ "data-testid": "flow-editor-block" })[0]), /Needs 'Read from a source' before it/);
  await act(async () => view.root.findAllByProps({ "data-testid": "flow-editor-block" })[0].findByProps({ children: "Move down" }).props.onClick());
  await act(async () => view.root.findByProps({ "aria-label": "Add a block" }).props.onChange({ target: { value: "approval" } }));
  await act(async () => view.root.findByProps({ children: "Add" }).props.onClick());
  await act(async () => view.root.findByProps({ children: "Publish" }).props.onClick());
  await flush();
  const [, , saved] = calls.find(([path, method]) => method === "PUT" && path === "/api/v1/team-flows/f1/draft");
  assert.deepEqual(JSON.parse(saved).blocks.map((block) => block.kind), ["gather", "compose", "approval"]);
  assert.ok(calls.some(([path, method]) => method === "POST" && path === "/api/v1/team-flows/f1/publish"));
  assert.match(text(view.root.findByProps({ role: "status" })), /Waiting for a second admin/);
  assert.equal(done, 1);
  act(() => view.unmount());
});

test("a flow changed outside the editor is not opened there, and a viewer gets no editing controls", async () => {
  const closed = stubbedApi({ "GET /api/v1/team-flows/f1/editor": { ...KINDS, may_change: true, editable: false, blocks: LINE, draft: null } });
  const { FlowEditor } = load("chat/work/flows/FlowEditor.tsx", { chatApiClient: closed.chatApiClient });
  const view = await render(FlowEditor, { flowId: "f1", workspaceId: "w1", onDone: () => {} });
  await flush();
  assert.equal(view.root.findAllByProps({ "data-testid": "flow-editor-closed" }).length, 1);
  act(() => view.unmount());
  const viewer = stubbedApi({ "GET /api/v1/team-flows/f1/editor": { ...KINDS, may_change: false, editable: true, blocks: LINE } });
  const { FlowEditor: Viewer } = load("chat/work/flows/FlowEditor.tsx", { chatApiClient: viewer.chatApiClient });
  const shown = await render(Viewer, { flowId: "f1", workspaceId: "w1", onDone: () => {} });
  await flush();
  for (const label of ["Publish", "Save draft", "Move up", "Remove block"]) {
    assert.equal(shown.root.findAllByProps({ children: label }).length, 0, label);
  }
  assert.match(text(shown.root.findByProps({ "data-testid": "flow-editor" })), /Source: jira/);
  act(() => shown.unmount());
});

test("the change that started the flow is offered only to a flow with a When, and a chosen one stays shown", () => {
  const options = readOptions({ sources: [{ key: "jira", title: "Jira" }, { key: "trigger", title: "The change", built_in: true }] });
  assert.deepEqual(shownOptions(options, false, "").map((option) => option.value), ["jira"]);
  assert.deepEqual(shownOptions(options, true, "").map((option) => option.value), ["jira", "trigger"]);
  assert.deepEqual(shownOptions(options, false, "trigger").map((option) => option.value), ["jira", "trigger"]);
});

test("the change that started the flow gets no window: the editor drops it and saves the query the server takes", async () => {
  const options = readOptions({ sources: [{ key: "jira", title: "Jira" },
    { key: "trigger", title: "The change", built_in: true, query_fields: ["limit"] }] });
  assert.deepEqual(options.map((option) => option.queryFields), [undefined, ["limit"]]);
  assert.deepEqual(queryFor({ since: "-24h", text: "printer" }, ["limit"]), {});
  assert.deepEqual(queryFor({ since: "-24h" }, null), { since: "-24h" });

  const windowed = [{ id: "a", kind: "gather", source: "trigger", query: { since: "-24h" } }, LINE[1]];
  const { calls, chatApiClient } = stubbedApi({
    "GET /api/v1/team-flows/f1/editor": { ...KINDS, may_change: true, editable: true, blocks: windowed, draft: null },
    "GET /api/v1/team-flows/sources": { sources: [{ key: "trigger", title: "The change that started this flow",
      built_in: true, query_fields: ["limit"] }] },
    "PUT /api/v1/team-flows/f1/draft": {}, "POST /api/v1/team-flows/f1/publish": { state: "published" } });
  const { FlowEditor } = load("chat/work/flows/FlowEditor.tsx", { chatApiClient });
  const view = await render(FlowEditor, { flowId: "f1", workspaceId: "w1", onDone: () => {} });
  await flush();
  const [gather] = view.root.findAllByProps({ "data-testid": "flow-editor-block" });
  assert.equal(gather.findAllByProps({ "aria-label": "What to read: when" }).length, 0);
  assert.match(text(gather.findByProps({ "data-testid": "flow-editor-query-none" })), /Reads exactly what started the run/);
  await act(async () => view.root.findByProps({ children: "Publish" }).props.onClick());
  await flush();
  const [, , saved] = calls.find(([path, method]) => method === "PUT" && path === "/api/v1/team-flows/f1/draft");
  assert.deepEqual(JSON.parse(saved).blocks[0].query, {});
  act(() => view.unmount());
});
