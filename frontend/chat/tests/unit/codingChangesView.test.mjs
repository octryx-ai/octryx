// Run: node --import ./tests/unit/register-ts.mjs --test tests/unit/codingChangesView.test.mjs
//
// The review workspace on a recorded change: real hunks as text, exact commits, explicit unavailable states, and
// feedback that names the repository and revision it was given on. Requests are stubs, the hook is the real one.
import { assert, test, act, button, flush, mount, text, unit } from "./phase20workSupport.mjs";
import { BASE, HEAD, checkout, file, line, loadWithRequests, refusal, view as changeView } from "./codingChangesSupport.mjs";

const run = (id, extra = {}) => ({ id, title: `Run ${id}`, work_item_id: "a", updated_at: null, ...extra });
const repositories = (...ids) => ids.map((id) => ({ repository_id: id, repository: `github:team/${id}`, has_change_record: true }));
const Editor = () => null;

async function open({ runs = [run("r1")], offered = repositories("web"), change = () => changeView([checkout("web", [file("src/a.ts")])]),
  listRepositories, units = [], events = [] } = {}) {
  const calls = { runs: [], repositories: [], changes: [], saved: [] };
  const i18n = loadWithRequests("../../i18n/index.ts", {});
  const { CodingReviewWorkspace } = loadWithRequests("CodingReviewWorkspace.tsx", {
    "/i18n/index": i18n,
    "/api/chatApiClient": { readJson: async (path) => { calls.runs.push(path); return { runs, next_before: null }; } },
    "./transport": {
      listRunRepositories: async (runId, signal) => {
        calls.repositories.push({ runId, signal });
        return listRepositories ? listRepositories(runId) : { run_id: runId, complete: true, repositories: offered };
      },
      getRunChanges: async (runId, ids, revision, signal) => {
        calls.changes.push({ runId, ids: [...ids], revision, signal });
        return change({ runId, ids: [...ids], revision });
      },
    },
    "/work/workCodingApi": { createCodingReviewEvent: async (_id, payload) => {
      calls.saved.push(payload);
      return { id: `saved-${calls.saved.length}`, status: "open", ...payload };
    } },
    "@monaco-editor/react": { Editor, DiffEditor: Editor },
  });
  const session = { id: "a", sourceKey: "A-1", workItem: { source_fields: {} }, repositories: ["first"], branches: ["main"] };
  const view = await mount(CodingReviewWorkspace, { session, detail: { changeUnits: units, reviewEventsPayload: { items: events } }, latestPlan: null });
  await flush();
  const group = (label) => view.root.findAll((node) => node.type === "div" && node.props.role === "group" && node.props["aria-label"] === label)[0];
  const click = async (node) => { await act(async () => { node.props.onClick(); }); await flush(); };
  const type = (value) => act(() => view.root.findAllByType("textarea")[0].props.onChange({ target: { value } }));
  const body = () => view.root.findAllByType("textarea")[0].props.value;
  return { view, calls, i18n, group, click, type, body, page: () => text(view.root) };
}

test("only runs of this Work item are asked for, and the diff shows its exact commits and lines", async () => {
  const { view, calls, page } = await open({ runs: [run("other", { work_item_id: "b" }), run("r1")] });
  assert.match(calls.runs[0], /work_item_id=a$/);
  assert.deepEqual(calls.repositories.map((call) => call.runId), ["r1"]);
  assert.deepEqual(calls.changes.map((call) => [call.runId, call.ids, call.revision]), [["r1", ["web"], ""]]);
  assert.ok(page().includes(BASE) && page().includes(HEAD));
  assert.match(page(), /old src\/a\.ts/);
  assert.match(page(), /new src\/a\.ts/);
  assert.equal(view.root.findAllByType(Editor).length, 0, "no empty source editor beside a real diff");
  act(() => view.unmount());
});

test("without a readable run nothing further is requested and planned files stay open for feedback", async () => {
  const { view, calls, page, group } = await open({ runs: [run("other", { work_item_id: "b" })], units: [unit("web", { expected_paths: ["src/a.ts"] })] });
  assert.equal(calls.repositories.length + calls.changes.length, 0);
  assert.match(page(), /No workflow run you can read/);
  assert.match(text(group("Planned files")), /src\/a\.ts/);
  act(() => view.unmount());
});

test("an unavailable change gives its reason and is never shown as no changes", async () => {
  const { view, page, group } = await open({ units: [unit("web", { repository_name: "web", expected_paths: ["src/a.ts"] })],
    change: () => changeView([checkout("web", [], { state: "unavailable", reason: "working_copy_unavailable", source: null, head: null })]) });
  assert.match(page(), /working copy is not available/);
  assert.match(page(), /does not say whether something changed/);
  assert.doesNotMatch(page(), /empty change|no file changed/);
  assert.match(text(group("Planned only")), /not proven complete/);
  act(() => view.unmount());
});

test("uncertainty, withheld content and cut lines are stated; repository text stays text", async () => {
  const markup = "<img src=x onerror=alert(1)>";
  const hunk = { old_start: 3, new_start: 3, heading: "", truncated: true, lines: [line("added", markup, { truncated: true })] };
  const { view, page, click, group } = await open({ change: () => changeView([checkout("web", [
    file("src/a.ts", { hunks: [hunk], truncated: true }), file(".env", { withheld: "sensitive_path", hunks: [], additions: null, deletions: null }),
  ], { source: "device_patch", head: null, uncertainties: ["reported_by_device"] })]) });
  assert.match(page(), /Reported by the device/);
  assert.ok(page().includes(markup));
  assert.equal(view.root.findAllByType("img").length, 0);
  assert.match(page(), /\[line shortened\]/);
  assert.match(page(), /Only part of this file's change is shown/);
  await click(group("github:team/web").findAllByType("button")[1]);
  assert.match(page(), /can hold credentials/);
  assert.match(page(), /line counts unknown/);
  act(() => view.unmount());
});

test("feedback on an unplanned file names its repository and revision and sends no invented source", async () => {
  const { view, calls, click, type } = await open({ units: [unit("api", { repository_name: "api", expected_paths: ["src/a.ts"] })] });
  type("Check this");
  await click(button(view, "Save feedback"));
  const [payload] = calls.saved;
  assert.equal(payload.file_path, "src/a.ts");
  assert.equal(payload.change_unit_id, null, "the Change Unit belongs to another repository");
  assert.equal(payload.original_content, null);
  assert.equal(JSON.stringify(payload.metadata), JSON.stringify({ source: "coding_review_workspace", repository_id: "web",
    repository: "github:team/web", change_run_id: "r1", change_revision: "sha256:1", change_base: BASE, change_head: HEAD }));
  act(() => view.unmount());
});

test("a draft never moves to the same path in another repository and survives hiding its own", async () => {
  const { view, calls, group, click, type, body } = await open({ offered: repositories("web", "api"),
    change: ({ ids }) => changeView(ids.map((id) => checkout(id, [file("src/a.ts")]))) });
  type("For web");
  await click(group("github:team/api").findByType("button"));
  assert.equal(body(), "");
  const box = view.root.findAll((node) => node.type === "input" && node.props.type === "checkbox")[0];
  await act(async () => { box.props.onChange(); });
  await flush();
  assert.deepEqual(calls.changes.map((call) => call.ids), [["web", "api"], ["api"]]);
  assert.equal(calls.changes[0].signal.aborted, true);
  await click(group("Other files with feedback").findByType("button"));
  assert.equal(body(), "For web");
  act(() => view.unmount());
});

test("selecting another repository keeps a draft on its unchanged file, and it can be saved", async () => {
  const { view, calls, click, type, body, page } = await open({ offered: repositories("web", "api"),
    // Like the server: the view's revision depends on the selection, a checkout's own does not.
    change: ({ ids }) => changeView(ids.map((id) => checkout(id, [file("src/a.ts")], { revision: `sha256:${id}` })),
      { revision: `sha256:view-${ids.join("-")}`, repository_count: 2 }) });
  type("For web");
  const boxes = view.root.findAll((node) => node.type === "input" && node.props.type === "checkbox");
  await act(async () => { boxes[1].props.onChange(); });
  await flush();
  assert.deepEqual(calls.changes.at(-1).ids, ["web"]);
  assert.equal(body(), "For web");
  assert.doesNotMatch(page(), /Draft for an earlier selection/);
  assert.match(page(), /new src\/a\.ts/);
  await click(button(view, "Save feedback"));
  const { metadata } = calls.saved[0];
  assert.deepEqual([metadata.repository_id, metadata.change_revision, metadata.change_checkout_revision],
    ["web", "sha256:view-web", "sha256:web"]);
  act(() => view.unmount());
});

test("feedback from an earlier revision says so, and its source is no evidence for a new save", async () => {
  const earlier = { id: "e1", event_type: "manual_edit", file_path: "src/a.ts", line_number: 42, severity: "medium", status: "open", body: "Old note",
    original_content: "old source", updated_content: "old edit", agent_context: {},
    metadata: { repository_id: "web", change_run_id: "r1", change_revision: "sha256:0" } };
  const { view, calls, i18n, click, type, page } = await open({ events: [earlier] });
  assert.match(page(), /line 42 · medium · earlier revision/);
  assert.match(page(), /human edit visible · not from this revision/);
  act(() => i18n.setLocale("de"));
  assert.match(page(), /Zeile 42 · Mittel · frühere Revision/);
  act(() => i18n.setLocale("en"));
  type("New note");
  await click(button(view, "Save feedback"));
  assert.equal(calls.saved[0].original_content, null);
  assert.equal(page().match(/earlier revision/g).length, 1, "the new comment is current");
  act(() => view.unmount());
});

test("a file without a shown path can be read but not commented on", async () => {
  const { view, type, page } = await open({ change: () => changeView([checkout("web", [
    file(null, { withheld: "unsafe_path", hunks: [] })])]) });
  type("Comment");
  assert.equal(button(view, "Save feedback").props.disabled, true);
  assert.match(page(), /not safe to show/);
  act(() => view.unmount());
});

test("a newer change is announced; the shown one stays until the reviewer loads it", async () => {
  let current = "sha256:1";
  const { view, calls, click, page } = await open({ change: ({ revision }) => {
    if (revision && revision !== current) throw refusal("change_view_stale", 409);
    return changeView([checkout("web", [file(current === "sha256:1" ? "src/a.ts" : "src/b.ts")])], { revision: current });
  } });
  await click(button(view, "Check for a newer change"));
  assert.match(page(), /This is the current change/);
  current = "sha256:2";
  await click(button(view, "Check for a newer change"));
  assert.match(page(), /You still see the earlier one/);
  assert.match(page(), /new src\/a\.ts/);
  await click(button(view, "Load the current change"));
  assert.match(page(), /new src\/b\.ts/);
  assert.deepEqual(calls.changes.map((call) => call.revision), ["", "sha256:1", "sha256:1", ""]);
  act(() => view.unmount());
});

test("a refused run and an answer for another run show no change, and can be tried again", async () => {
  let answer = () => { throw refusal("unknown_run", 404); };
  const { view, calls, click, page } = await open({ listRepositories: (runId) => answer(runId) });
  assert.match(text(view.root.findByProps({ role: "alert" })), /no access to it/);
  assert.doesNotMatch(page(), /server words/);
  answer = () => ({ run_id: "r9", complete: true, repositories: repositories("web") });
  await click(button(view, "Try again"));
  assert.match(text(view.root.findByProps({ role: "alert" })), /did not belong to this run/);
  assert.equal(calls.changes.length, 0);
  act(() => view.unmount());
});

test("the change follows the language; code, paths and names stay as they are", async () => {
  const { view, i18n, page } = await open();
  act(() => i18n.setLocale("de"));
  assert.match(page(), /Erfasste Commits/);
  assert.match(page(), /nicht geplant/);
  assert.ok(button(view, "Feedback speichern"));
  assert.match(page(), /new src\/a\.ts/);
  assert.match(page(), /github:team\/web/);
  act(() => i18n.setLocale("en"));
  assert.match(page(), /Recorded commits/);
  act(() => view.unmount());
});

test("new repositories appear only on explicit reload and a partial selection stays explicit", async () => {
  let offered = repositories("web", "api");
  let current = "sha256:1";
  const { view, click, calls, page } = await open({
    listRepositories: (run_id) => ({ run_id, complete: true, repositories: offered }),
    change: ({ ids, revision }) => {
      if (revision && revision !== current) throw refusal("change_view_stale", 409);
      return changeView(ids.map((id) => checkout(id, [file("src/a.ts")])), { revision: current, repository_count: offered.length });
    },
  });
  const boxes = () => view.root.findAll((node) => node.type === "input" && node.props.type === "checkbox");
  await act(async () => { boxes()[1].props.onChange(); });
  await flush();
  offered = repositories("web", "api", "docs");
  current = "sha256:2";
  await click(button(view, "Check for a newer change"));
  assert.equal(calls.repositories.length, 1);
  assert.equal(boxes().length, 2);
  await click(button(view, "Load the current change"));
  assert.equal(calls.repositories.length, 2);
  assert.deepEqual(boxes().map((box) => box.props.checked), [true, false, false]);
  assert.deepEqual(calls.changes.at(-1).ids, ["web"]);
  assert.match(page(), /1 of 3 selected/);
  act(() => view.unmount());
});

test("a draft stays on its old revision and cannot be silently saved on the refreshed file", async () => {
  let current = "sha256:1";
  const { view, click, group, type, body, page, calls } = await open({ change: ({ revision }) => {
    if (revision && revision !== current) throw refusal("change_view_stale", 409);
    const head = current === "sha256:1" ? HEAD : "c".repeat(40);
    return changeView([checkout("web", [file("src/a.ts")], { head })], { revision: current });
  } });
  type("Earlier draft");
  current = "sha256:2";
  await click(button(view, "Check for a newer change"));
  await click(button(view, "Load the current change"));
  assert.equal(body(), "Earlier draft");
  assert.match(page(), /Draft for an earlier selection/);
  assert.equal(button(view, "Save feedback").props.disabled, true);
  await click(group("github:team/web").findByType("button"));
  assert.equal(body(), "");
  type("New note");
  await click(button(view, "Save feedback"));
  assert.equal(calls.saved[0].metadata.change_revision, current);
  await click(group("Other files with feedback").findByType("button"));
  assert.equal(body(), "Earlier draft");
  assert.equal(button(view, "Save feedback").props.disabled, true);
  act(() => view.unmount());
});

test("a changed offer between the two reads cannot prove an unchanged file", async () => {
  let offer = repositories("web");
  const { view, page, group, click, calls } = await open({
    units: [unit("api", { repository_name: "api", expected_paths: ["src/later.ts"] })],
    listRepositories: (run_id) => ({ run_id, complete: true, repositories: offer }),
    change: ({ ids }) => changeView(ids.map((id) => checkout(id, [file("src/a.ts")])), { repository_count: 2 }),
  });
  assert.match(text(group("Planned only")), /not proven complete/);
  assert.match(page(), /You still see the earlier one/);
  offer = repositories("web", "api");
  await click(button(view, "Load the current change"));
  assert.deepEqual(calls.changes.at(-1).ids, ["web", "api"]);
  assert.match(page(), /2 of 2 selected/);
  assert.match(text(group("Planned only")), /not part of the recorded change/);
  act(() => view.unmount());
});

test("a changed device patch with the same base cannot inherit feedback", async () => {
  let current = "sha256:1";
  const { view, click, type, body, group, page } = await open({ change: ({ revision }) => {
    if (revision && revision !== current) throw refusal("change_view_stale", 409);
    const patch = checkout("web", [file("src/a.ts")], { source: "device_patch", head: null, recorded_head: null });
    return changeView([patch], { revision: current });
  } });
  type("Earlier patch");
  current = "sha256:2";
  await click(button(view, "Check for a newer change"));
  await click(button(view, "Load the current change"));
  assert.equal(body(), "Earlier patch");
  assert.doesNotMatch(page(), /new src\/a\.ts/);
  await click(group("github:team/web").findByType("button"));
  assert.equal(body(), "");
  assert.match(page(), /new src\/a\.ts/);
  act(() => view.unmount());
});

test("an omitted selected repository prevents displaying a partial answer as complete", async () => {
  const { view, page } = await open({ offered: repositories("web", "api") });
  assert.match(page(), /did not belong to this run/);
  assert.doesNotMatch(page(), /new src\/a\.ts/);
  act(() => view.unmount());
});
