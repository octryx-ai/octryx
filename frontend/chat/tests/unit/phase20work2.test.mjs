import { assert, test, feedbackFilesFirst, button, text, act, flush, mount, unit, loadCoding } from "./phase20workSupport.mjs";
import { withoutRuns } from "./codingChangesSupport.mjs";

// ---- Code review -------------------------------------------------------------------------------

test("a failed save keeps text, file and draft; feedback for one file never moves to another", async () => {
  const events = [{ id: "e1", event_type: "inline_comment", file_path: "src/b.ts", body: "Check", metadata: {}, agent_context: {} }];
  assert.deepEqual(feedbackFilesFirst(["src/a.ts", "src/b.ts"], events), ["src/b.ts", "src/a.ts"]);
  const sent = [];
  let down = true;
  const { CodingReviewWorkspace } = loadCoding("CodingReviewWorkspace.tsx", {
    ...withoutRuns,
    "/work/workCodingApi": { createCodingReviewEvent: async (_id, payload) => {
      sent.push(payload);
      if (down) throw new Error("not saved");
      return { ...events[0], id: "e2", file_path: payload.file_path, body: payload.body };
    } },
    "@monaco-editor/react": { Editor: () => null, DiffEditor: () => null },
  });
  const session = { id: "a", sourceKey: "A-1", workItem: { source_fields: {} }, repositories: [], branches: [] };
  const detail = { changeUnits: [unit("web", { expected_paths: ["src/a.ts", "src/b.ts"] })], reviewEventsPayload: { items: events } };
  const view = await mount(CodingReviewWorkspace, { session, detail, latestPlan: { id: "p1", version: 2, status: "approved", title: "Plan" } });
  const body = () => view.root.findAllByType("textarea")[0];
  const file = (name) => view.root.find((node) => node.type === "button" && text(node).startsWith(name));
  assert.match(file("src/b.ts").props.className, /is-active/, "the file with feedback opens first");
  assert.match(text(view.root), /Plan v2 · Approved/);
  act(() => body().props.onChange({ target: { value: "Keep the guard" } }));
  await act(async () => { button(view, "Save feedback").props.onClick(); });
  await flush();
  assert.equal(text(view.root.findByProps({ role: "alert" })), "not saved");
  assert.equal(body().props.value, "Keep the guard");
  act(() => file("src/a.ts").props.onClick());
  assert.equal(body().props.value, "", "the other file starts empty");
  assert.equal(view.root.findAllByProps({ role: "alert" }).length, 0);
  assert.match(text(file("src/b.ts")), /unsaved feedback/);
  act(() => file("src/b.ts").props.onClick());
  assert.equal(body().props.value, "Keep the guard");
  down = false;
  await act(async () => { button(view, "Save feedback").props.onClick(); });
  await flush();
  assert.equal(body().props.value, "");
  assert.deepEqual(sent.map((payload) => payload.file_path), ["src/b.ts", "src/b.ts"]);
  act(() => view.unmount());
});
