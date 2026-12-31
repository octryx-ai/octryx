// Run: node --import ./tests/unit/register-ts.mjs --test tests/unit/codingReviewSource.test.mjs
//
// Review evidence is only source that was really captured: generated text is neither sent, nor shown as code.
import { assert, test, button, text, act, flush, mount, unit, loadCoding } from "./phase20workSupport.mjs";
import { withoutRuns } from "./codingChangesSupport.mjs";
import { capturedSourceOf, isLegacySourcePlaceholder, latestCapturedSource, sourceEvidence } from "../../src/chat/coding/codingReviewSource.ts";
import { buildFeedbackContext } from "../../src/chat/coding/codingReviewWorkspaceModel.ts";

const FILE = "src/a.ts";
const MISSING = { state: "missing" };
const captured = (content) => ({ state: "captured", content });
const legacy = (file = FILE) => [
  `// Review target: ${file}`, "// Work item: A-1", "// Repository: pending", "// Branch: pending", "",
  "// No captured source snapshot is attached yet.",
  "// Reviewer feedback saved here is persisted as agent feedback context.",
].join("\n");
const event = (id, extra = {}) => ({ id, work_item_id: "a", event_type: "inline_comment", file_path: FILE, status: "open", body: "Check",
  original_content: null, updated_content: null, metadata: {}, agent_context: {}, ...extra });

// ---- model ----------------------------------------------------------------------------------

test("only the complete generated text for the event's own file is the legacy placeholder", () => {
  assert.equal(isLegacySourcePlaceholder(legacy(), FILE), true);
  assert.equal(isLegacySourcePlaceholder(legacy("src/b.ts"), FILE), false);
  for (const real of [`${legacy()}\nexport const a = 1;`, `const quoted = 1;\n${legacy()}`, `${legacy()}\n`,
    "// No captured source snapshot is attached yet.", ""]) {
    assert.equal(isLegacySourcePlaceholder(real, FILE), false);
    assert.deepEqual(capturedSourceOf(event("e", { original_content: real })), captured(real), "real source is kept unchanged");
  }
});

test("absence, the placeholder and an empty file are different states", () => {
  assert.deepEqual(capturedSourceOf(event("none")), MISSING);
  assert.deepEqual(capturedSourceOf(event("undefined", { original_content: undefined, metadata: undefined })), MISSING);
  assert.deepEqual(capturedSourceOf(event("old", { original_content: legacy() })), MISSING);
  assert.deepEqual(capturedSourceOf(event("empty", { original_content: "" })), captured(""));
});

test("an empty file survives an API that stores blank text as null; missing source claims nothing", () => {
  const sent = sourceEvidence(captured(""));
  assert.equal(sent.original_content, "");
  assert.deepEqual(capturedSourceOf(event("stored", { original_content: null, metadata: sent.metadata })), captured(""));
  assert.deepEqual(sourceEvidence(MISSING), { original_content: null, metadata: {} });
  assert.deepEqual(sourceEvidence(captured("  a\n")), { original_content: "  a\n", metadata: {} });
});

test("a later placeholder or event without source never hides an earlier real capture", () => {
  const events = [event("1", { original_content: "first" }), event("2", { original_content: "second" }),
    event("3", { original_content: legacy() }), event("4")];
  assert.deepEqual(latestCapturedSource(events), captured("second"));
  assert.deepEqual(latestCapturedSource([...events, event("5", { original_content: "" })]), captured(""));
  assert.deepEqual(latestCapturedSource([]), MISSING);
});

test("the feedback context drops the placeholder, keeps the feedback and does not change the event", () => {
  const old = event("1", { event_type: "manual_edit", original_content: legacy(), updated_content: "kept" });
  const real = event("2", { event_type: "manual_edit", original_content: "real" });
  const context = buildFeedbackContext([old, real]);
  assert.deepEqual(context.human_edits.map((entry) => [entry.original_content, entry.updated_content]), [[null, "kept"], ["real", null]]);
  assert.equal(context.event_count, 2);
  assert.equal(old.original_content, legacy());
});

// ---- the workspace ----------------------------------------------------------------------------

const Editor = () => null;
const DiffEditor = () => null;

async function openWorkspace(events) {
  const sent = [];
  // The test switches the same language store the workspace reads.
  const i18n = loadCoding("../../i18n/index.ts", {});
  const { CodingReviewWorkspace } = loadCoding("CodingReviewWorkspace.tsx", {
    ...withoutRuns,
    "/i18n/index": i18n,
    "/work/workCodingApi": { createCodingReviewEvent: async (_id, payload) => {
      sent.push(payload);
      // As the API stores it: blank text becomes null.
      return event(`saved-${sent.length}`, { ...payload, original_content: payload.original_content?.trim() || null });
    } },
    "@monaco-editor/react": { Editor, DiffEditor },
  });
  const session = { id: "a", sourceKey: "A-1", workItem: { source_fields: {} }, repositories: [], branches: [] };
  const detail = { changeUnits: [unit("web", { expected_paths: [FILE] })], reviewEventsPayload: { items: events } };
  const view = await mount(CodingReviewWorkspace, { session, detail, latestPlan: null });
  const save = async (body) => {
    act(() => view.root.findAllByType("textarea")[0].props.onChange({ target: { value: body } }));
    await act(async () => { button(view, "Save feedback").props.onClick(); });
    await flush();
  };
  const badge = () => text(view.root.findByProps({ className: "work-badge" }));
  return { view, sent, save, badge, i18n };
}

test("without captured source nothing generated is shown or sent, also on the next save", async () => {
  for (const events of [[], [event("old", { original_content: legacy() })]]) {
    const { view, sent, save, badge } = await openWorkspace(events);
    assert.equal(view.root.findByType(Editor).props.value, "");
    assert.equal(badge(), "source not captured");
    await save("First");
    await save("Second");
    assert.deepEqual(sent.map((payload) => payload.original_content), [null, null]);
    assert.deepEqual(sent.map((payload) => payload.body), ["First", "Second"]);
    act(() => view.unmount());
  }
});

test("real source is shown and sent unchanged, even below a later placeholder", async () => {
  const { view, sent, save, badge } = await openWorkspace([
    event("1", { original_content: "const a = 1;" }), event("2", { original_content: legacy() })]);
  assert.equal(view.root.findByType(Editor).props.value, "const a = 1;");
  assert.equal(badge(), "read only context");
  await save("Keep");
  assert.equal(sent[0].original_content, "const a = 1;");
  assert.equal(JSON.stringify(sent[0].metadata), JSON.stringify({ source: "coding_review_workspace" }));
  act(() => view.unmount());
});

test("an empty file stays an empty file after a save", async () => {
  const { view, sent, save, badge } = await openWorkspace([event("1", { original_content: "" })]);
  assert.equal(badge(), "empty file");
  await save("First");
  await save("Second");
  assert.deepEqual(sent.map((payload) => payload.original_content), ["", ""]);
  assert.equal(badge(), "empty file");
  act(() => view.unmount());
});

test("a human edit is compared only with captured source, and stays visible without one", async () => {
  const edit = { event_type: "manual_edit", updated_content: "const a = 2;" };
  const without = await openWorkspace([event("1", { ...edit, original_content: legacy() })]);
  assert.equal(without.view.root.findAllByType(DiffEditor).length, 0);
  assert.equal(without.view.root.findByType(Editor).props.value, "const a = 2;");
  assert.equal(without.badge(), "human edit visible · source not captured");
  act(() => without.view.unmount());

  const withSource = await openWorkspace([event("1", { ...edit, original_content: "const a = 1;" })]);
  const diff = withSource.view.root.findByType(DiffEditor).props;
  assert.deepEqual([diff.original, diff.modified], ["const a = 1;", "const a = 2;"]);
  act(() => withSource.view.unmount());
});

test("the source state follows the language", async () => {
  const { view, badge, i18n } = await openWorkspace([]);
  act(() => i18n.setLocale("de"));
  assert.equal(badge(), "Quelltext nicht erfasst");
  act(() => i18n.setLocale("en"));
  assert.equal(badge(), "source not captured");
  act(() => view.unmount());
});
