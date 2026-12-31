// Run: node --import ./tests/unit/register-ts.mjs --test tests/unit/codingReviewMemory.test.mjs
//
// Closing the Changes step unmounts the review workspace, and the page's Refresh unmounts the whole session detail. Saved
// feedback, unsaved drafts and a save that is still running belong to the Coding page and survive both. Requests are stubs.
import { createElement } from "react";
import { assert, test, act, button, flush, mount, text } from "./phase20workSupport.mjs";
import { checkout, file, loadWithRequests, view as changeView } from "./codingChangesSupport.mjs";
import { createReviewMemory } from "../../src/chat/coding/codingReviewMemory.ts";
import { buildCodingSessionSummary } from "../../src/chat/coding/codingSessionModel.ts";

const Null = () => null;
const item = (id) => ({ id, source_key: id.toUpperCase(), title: `Item ${id}`, description: "", source_status: "Open", work_state: "planning",
  sync_state: "imported", labels: [], fix_versions: [], components: [], linked_issues: [], source_fields: {}, source_url: null });
const sessionOf = (id) => buildCodingSessionSummary({ item: item(id), changePlans: [], changeUnits: [], agentSessions: [], pullRequestUrls: [] });
const detailOf = (id, events = []) => ({ workItem: item(id), changePlans: [], changeUnits: [], reviewerPayload: null, stateEvents: [], pipelineTrace: null,
  reviewEventsPayload: { items: events }, auditReport: null, cicdPipelineTraces: null, cicdFindings: null, observability: null });

function detailStubs(save) {
  return {
    "/CodingAuditPanel": { CodingAuditPanel: Null },
    "/CodingExecutionTrace": { CodingExecutionTrace: Null },
    "/CodingPipelineTracePanel": { CodingPipelineTracePanel: Null },
    "/CodingRuntimeObservability": { RuntimeObservabilityDeepDive: Null },
    "/CodingReviewsPanel": { CodingReviewsPanel: Null },
    "/CodingWorkspaceEvidence": { CodingWorkspaceEvidence: Null },
    "/CodingTestsEvidence": { CodingTestsEvidence: Null },
    "/CodingWorkActionPanel": { CodingWorkActionPanel: Null },
    "/CodingSessionHeader": { CodingSessionHeader: Null },
    "/CodingPlanEvidence": { CodingPlanEvidence: Null },
    "/CodingExternalActivity": { CodingExternalActivity: Null },
    "/CodingProcessEvidence": { CodingProcessTrace: Null, TaskChatSummary: Null },
    "/CodingSessionOverview": { CodingSessionCockpit: Null, CodingSessionFacts: Null },
    "/codingDetailParts": { ExternalLinkList: Null },
    "/layout/LoadingState": { LoadingState: Null },
    "/format/TimeText": { TimeText: Null },
    "/api/chatApiClient": { readJson: async (path) => {
      const id = /work_item_id=([^&]+)/.exec(path)[1];
      return { runs: [{ id: "r1", title: "Run", work_item_id: id, updated_at: null }], next_before: null };
    } },
    "./transport": {
      listRunRepositories: async (run_id) => ({ run_id, complete: true,
        repositories: [{ repository_id: "web", repository: "github:team/web", has_change_record: true }] }),
      getRunChanges: async () => changeView([checkout("web", [file("src/a.ts"), file("src/b.ts")])], { repository_count: 1 }),
    },
    "/work/workCodingApi": { createCodingReviewEvent: save },
    "@monaco-editor/react": { Editor: Null, DiffEditor: Null },
  };
}

function controls(view) {
  const click = async (node) => { await act(async () => { node.props.onClick(); }); await flush(); };
  const areas = () => view.root.findAllByType("textarea");
  return {
    view, click, areas,
    toggle: () => click(view.root.find((node) => node.type === "section" && node.props["data-testid"] === "coding-step-changes")
      .findAllByType("button")[0]),
    type: (value) => act(() => areas()[0].props.onChange({ target: { value } })),
    choose: (name) => click(view.root.find((node) => node.type === "button" && text(node).startsWith(name))),
    count: (words) => text(view.root).split(words).length - 1,
  };
}

async function open(save) {
  const { CodingSessionDetail } = loadWithRequests("CodingSessionDetail.tsx", detailStubs(save));
  const reviewMemory = createReviewMemory();
  const props = (id, events) => ({ session: sessionOf(id), detail: detailOf(id, events), loading: false, activeTab: "changes", startingAgent: false,
    reviewMemory, onTabChange: () => {}, onStartAgent: () => {}, onRestartAgent: () => {} });
  const view = await mount(CodingSessionDetail, props("a"));
  return {
    ...controls(view),
    show: async (id, events) => { await act(async () => { view.update(createElement(CodingSessionDetail, props(id, events))); }); await flush(); },
  };
}

// The whole Coding page on session "a" with its Changes step open; `startRefresh` holds the list read until `finishRefresh`.
async function openPage(save) {
  let listRead = Promise.resolve();
  let release;
  const search = "?area=coding&coding_view=sessions&work_item_id=a";
  const window = {
    location: { search, href: `https://app.test/chat${search}` }, history: { state: null, replaceState: () => {} },
    localStorage: { getItem: () => null, setItem: () => {}, removeItem: () => {} },
    addEventListener: () => {}, removeEventListener: () => {}, dispatchEvent: () => true,
  };
  const { CodingAreaWorkspace } = loadWithRequests("CodingAreaWorkspace.tsx", {
    ...detailStubs(save),
    "./codingApi": {
      loadCodingWorkspaceData: async () => {
        await listRead;
        return { items: [item("a")], repositoryProfiles: [], sessionCandidates: [{ work_item: item("a"), change_plans: [], change_units: [],
          state_events: [], agent_sessions: [], pull_requests: [{ pr_url: "https://scm.test/pr/1" }], review_summary: null }] };
      },
      loadCodingSessionDetail: async (id) => detailOf(id),
    },
    "/useActiveWorkspace": { useActiveWorkspace: () => ["w1", () => {}] },
    "/CodingAreaSidebar": { CodingAreaSidebar: Null },
    "/CodingConfigurePages": { CodingConfigurePages: Null },
    "/CodingSessionStartDialog": { CodingSessionStartDialog: Null },
  }, { window, URL });
  const page = controls(await mount(CodingAreaWorkspace, {}));
  await page.toggle();
  return {
    ...page,
    startRefresh: async () => {
      listRead = new Promise((resolve) => { release = resolve; });
      await page.click(page.view.root.find((node) => node.type === "button" && node.props["aria-label"] === "Refresh"));
      assert.equal(page.areas().length, 0, "the session detail is unmounted while the list loads");
    },
    finishRefresh: async () => { await act(async () => { release(); }); await flush(); },
  };
}

const answer = (id, payload) => ({ id, work_item_id: "a", status: "open", ...payload });

test("saved feedback and another file's draft are still there after the step was closed", async () => {
  const saved = [];
  const { view, click, areas, show, toggle, type, choose, count } = await open(async (_id, payload) => {
    saved.push(answer(`saved-${saved.length + 1}`, payload));
    return saved.at(-1);
  });
  type("Saved note");
  await click(button(view, "Save feedback"));
  await choose("src/b.ts");
  type("Unsaved text");
  await toggle();
  assert.equal(areas().length, 0, "a closed step renders no body");
  await toggle();
  assert.equal(areas()[0].props.value, "Unsaved text");
  await choose("src/a.ts");
  assert.equal(count("Saved note"), 1);
  assert.equal(areas()[0].props.value, "");
  await show("a", saved);
  assert.equal(count("Saved note"), 1, "the reloaded detail does not repeat it");
  act(() => view.unmount());
});

test("a save that finishes while the step is closed is kept, and only for its own session", async () => {
  let finish;
  const { view, areas, show, toggle, type, count } = await open((_id, payload) =>
    new Promise((resolve) => { finish = () => resolve(answer("late", payload)); }));
  type("Late note");
  await act(async () => { button(view, "Save feedback").props.onClick(); });
  await toggle();
  await toggle();
  assert.equal(button(view, "Save feedback").props.disabled, true, "the running save cannot be sent twice");
  await show("b");
  await act(async () => { finish(); });
  await flush();
  assert.equal(count("Late note"), 0);
  await show("a");
  assert.equal(count("Late note"), 1);
  assert.equal(areas()[0].props.value, "");
  act(() => view.unmount());
});

test("the page's Refresh keeps every draft and the chosen file", async () => {
  const { view, areas, type, choose, startRefresh, finishRefresh } = await openPage(async () => { throw new Error("not expected"); });
  type("Draft for a");
  await choose("src/b.ts");
  type("Draft for b");
  await startRefresh();
  await finishRefresh();
  assert.equal(areas()[0].props.value, "Draft for b", "the chosen file is still open with its text");
  await choose("src/a.ts");
  assert.equal(areas()[0].props.value, "Draft for a");
  act(() => view.unmount());
});

test("a save that fails during the page's Refresh keeps its text and shows its message", async () => {
  let fail;
  const { view, areas, type, count, startRefresh, finishRefresh } = await openPage(() =>
    new Promise((_resolve, reject) => { fail = () => reject(new Error("Feedback store unavailable")); }));
  type("Unsaved note");
  await act(async () => { button(view, "Save feedback").props.onClick(); });
  await startRefresh();
  await act(async () => { fail(); });
  await finishRefresh();
  assert.equal(areas()[0].props.value, "Unsaved note");
  assert.equal(count("Feedback store unavailable"), 1);
  assert.equal(button(view, "Save feedback").props.disabled, false, "the save can be sent again");
  act(() => view.unmount());
});
