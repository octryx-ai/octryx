import { assert, test, createElement, TestRenderer, readWorkFilters, storeWorkFilters, restoreWorkPosition, attentionFirst, stillReason, runNextStep, runsNeedingYouFirst, nextReviewPlanId, oldestPlansFirst, repositoryImpactRows, problemIntakesFirst, EMPTY_WORK_FILTERS, button, byTestId, load, server, text, loadStubbed, act, flush, mount, item, blockedBy, run, storage, fakePage, POINT, plan, intake, unit } from "./phase20workSupport.mjs";

test("filters survive leaving for a run, per Workspace; unusable or missing storage means no filters", () => {
  const sessionStorage = storage();
  globalThis.window = { sessionStorage };
  storeWorkFilters("w1", { ...EMPTY_WORK_FILTERS, search: "login", labels: ["web"] });
  assert.deepEqual(readWorkFilters("w1"), { ...EMPTY_WORK_FILTERS, search: "login", labels: ["web"] });
  assert.deepEqual(readWorkFilters("w2"), EMPTY_WORK_FILTERS, "another Workspace keeps its own");
  storeWorkFilters("w1", EMPTY_WORK_FILTERS);
  assert.equal(sessionStorage.values.size, 0, "a reset leaves nothing behind");
  for (const broken of ["{", "null", '{"search":7,"labels":"web","assignees":[1]}']) {
    sessionStorage.getItem = () => broken;
    assert.deepEqual(readWorkFilters("w1"), EMPTY_WORK_FILTERS, broken);
  }
  globalThis.window = {};
  assert.deepEqual(readWorkFilters("w1"), EMPTY_WORK_FILTERS);
  assert.doesNotThrow(() => storeWorkFilters("w1", EMPTY_WORK_FILTERS));
});

test("board cards that stand still come first and say why; ordinary cards keep their order and text", async () => {
  const items = [item("a"), item("b", { automation_eligibility: blockedBy("missing_acceptance_criteria") }), item("c")];
  assert.deepEqual(attentionFirst(items).map((entry) => entry.id), ["b", "a", "c"]);
  assert.deepEqual(items.map((entry) => entry.id), ["a", "b", "c"], "the list itself is not reordered");
  assert.equal(stillReason(items[1]), "No acceptance criteria");
  assert.equal(stillReason(item("d", { work_state: "blocked" })), "No reason recorded");
  assert.equal(stillReason(items[0]), "");
  assert.equal(stillReason(item("e", { work_state: "done", automation_eligibility: blockedBy("missing_description") })), "");

  const { WorkBoard } = load("chat/work/WorkAreaViews.tsx");
  const view = await mount(WorkBoard, { items, hasIntakes: false, onOpenItem: () => {} });
  const cards = view.root.findAll((node) => node.type === "button" && node.props.className === "work-card");
  assert.deepEqual(cards.map((card) => card.props["data-work-item-id"]), ["b", "a", "c"]);
  assert.match(text(cards[0]), /Blocked.*No acceptance criteria/);
  act(() => view.unmount());
});

test("closing returns to the same card and scroll position, or to the next plan once the opened one is decided", () => {
  const cards = fakePage([{ name: "a", attributes: { "data-work-item-id": "a" } }, { name: "b", attributes: { "data-work-item-id": "b" } }]);
  assert.equal(restoreWorkPosition(POINT, cards.root), true);
  assert.deepEqual(cards.focused, ["b"]);
  assert.equal(cards.body.scrollTop, 340);

  const table = fakePage([{ name: "row", attributes: { "data-row-key": "b" } }]);
  restoreWorkPosition(POINT, table.root);
  assert.deepEqual(table.focused, ["row"]);

  const plans = fakePage([{ name: "next", attributes: { "data-plan-id": "p2" } }]);
  restoreWorkPosition({ ...POINT, planId: "p1" }, plans.root);
  assert.deepEqual(plans.focused, ["next"], "the decided plan left the queue");

  const other = fakePage([{ name: "x", attributes: { "data-work-item-id": "x" } }], 12);
  assert.equal(restoreWorkPosition(POINT, other.root), false, "another Workspace's list is left alone");
  assert.equal(other.body.scrollTop, 12);
  assert.deepEqual(other.focused, []);
});

test("focus the panel already returned is not moved again", () => {
  const cards = fakePage([{ name: "b", attributes: { "data-work-item-id": "b" } }, { name: "story", attributes: {} }]);
  cards.root.activeElement = cards.root.querySelectorAll()[1];
  restoreWorkPosition(POINT, cards.root);
  assert.deepEqual(cards.focused, []);
  assert.equal(cards.body.scrollTop, 340);
});

test("a reload of the same Workspace keeps the loaded items on screen; the first load and a failure without items do not", () => {
  const { useWorkAreaItems } = loadStubbed("chat/work/useWorkAreaState.ts", {
    useWorkAreaData: {}, usePluginSlots: {}, pluginUiApi: {}, pluginUiModel: {}, workspaceSettingsLink: {},
    useMyWork: { useMyWork: () => ({ state: { kind: "unavailable" }, scope: "all", scopeChosen: true, changing: false, setScope: () => {} }) },
    useWorkDetailSelection: { useWorkDetailSelection: () => ({ selectedItemId: null, selectedPlanId: null, selection: { item: null } }) },
    useFullWorkItem: { useFullWorkItem: () => null },
  });
  const seen = (data) => {
    let result;
    const Probe = () => {
      result = useWorkAreaItems("w1", data, { filters: EMPTY_WORK_FILTERS, reloadToken: 0, activeNav: "board", handleEmptyAction: () => {} }, true);
      return null;
    };
    let view;
    act(() => { view = TestRenderer.create(createElement(Probe)); });
    act(() => view.unmount());
    return result.showItems;
  };
  assert.equal(seen({ items: [], loading: true, error: null }), false);
  assert.equal(seen({ items: [item("a")], loading: true, error: null }), true);
  assert.equal(seen({ items: [item("a")], loading: false, error: "down" }), true);
  assert.equal(seen({ items: [], loading: false, error: "down" }), false);
  assert.equal(seen({ items: [], loading: false, error: null }), true, "an empty Workspace shows its empty state");
});

// ---- Item to run and decision ------------------------------------------------------------------

test("a run's next step goes to the place that decides it", () => {
  assert.deepEqual(runNextStep(run("r1", "waiting", { waiting_kind: "awaiting_approval" })),
    { label: "Open decision", href: "/chat?session_id=session-r1", needsYou: true });
  assert.deepEqual(runNextStep(run("r1", "waiting", { waiting_kind: "awaiting_approval", waiting_reason: "spec_approval", session_id: null })),
    { label: "Review the spec", href: "/chat?area=work&work_view=spec_studio&run_id=r1", needsYou: true });
  assert.equal(runNextStep(run("r1", "paused", { pause_reason: "checks_failed" })).label, "Open paused run");
  assert.deepEqual(runNextStep(run("r1", "waiting", { waiting_kind: "watching" })),
    { label: "Open the chat", href: "/chat?session_id=session-r1", needsYou: false }, "an external wait is not the person's decision");
  assert.equal(runNextStep(run("r1", "running", { session_id: null })), null);
  assert.equal(runNextStep(run("r1", "completed", { workflow_key: "pr-review-bot" })), null, "the review bot has no conversation");
});

test("an older run that needs a decision is never counted away behind newer ones", async () => {
  const runs = [1, 2, 3, 4, 5, 6].map((index) => run(`n${index}`, "completed"));
  runs.push(run("old", "waiting", { waiting_kind: "awaiting_approval" }));
  assert.equal(runsNeedingYouFirst(runs)[0].id, "old");
  const srv = server(() => ({ status: 200, body: { runs } }));
  const { WorkItemRuns } = load("chat/work/WorkItemRuns.tsx", { fetch: srv.fetch });
  const view = await mount(WorkItemRuns, { item: item("a") });
  const rows = byTestId(view, "work-detail-runs")[0].findAllByType("li");
  assert.match(text(rows[0]), /Run old.*Waiting for an approval.*Open decision/);
  assert.equal(rows[0].findByType("a").props.href, "/chat?session_id=session-old");
  assert.equal(rows[0].findByType("a").props["aria-label"], "Open decision: Run old");
  act(() => view.unmount());
});

test("runs that cannot be read say so and can be read again", async () => {
  let down = true;
  const srv = server(() => (down ? { status: 503, body: { detail: "runs unavailable" } } : { status: 200, body: { runs: [run("r1", "running")] } }));
  const { WorkItemRuns } = load("chat/work/WorkItemRuns.tsx", { fetch: srv.fetch });
  const view = await mount(WorkItemRuns, { item: item("a") });
  assert.match(text(view.root), /runs unavailable/);
  down = false;
  await act(async () => { button(view, "Try again").props.onClick(); });
  await flush();
  assert.match(text(view.root), /Run r1/);
  assert.doesNotMatch(text(view.root), /runs unavailable/);
  act(() => view.unmount());
});

test("the review queue lists the longest waiting plan first and marks the next one after a decision", async () => {
  const rows = [plan("new", "2026-10-03T10:00:00"), plan("old", "2026-10-01T10:00:00")];
  assert.deepEqual(oldestPlansFirst(rows).map((row) => row.id), ["old", "new"]);
  assert.equal(nextReviewPlanId(rows, "decided"), "new");
  assert.equal(nextReviewPlanId(rows, "old"), null, "the open plan still waits");
  assert.equal(nextReviewPlanId(rows, null), null);

  const { WorkPlanList } = load("chat/work/WorkPlanList.tsx");
  const props = { mode: "reviews", reloadKey: 0, selectedPlanId: "decided", onOpenPlan: () => {},
    load: async () => ({ items: rows, next_cursor: null, status_counts: { ready_for_review: 2 } }) };
  const view = await mount(WorkPlanList, props);
  const shown = view.root.findAllByType("tr").slice(1);
  assert.match(text(shown[0]), /OLD.*Next to review/);
  assert.doesNotMatch(text(shown[1]), /Next to review/);
  assert.equal(shown[0].findByType("button").props["data-plan-id"], "old");
  assert.ok(shown[0].findAllByType("td").every((cell) => cell.props["data-label"]), "each cell is labelled for the phone layout");
  act(() => view.unmount());
});

test("a partly loaded queue keeps the server's order and does not claim which plan is next", async () => {
  const rows = [plan("new", "2026-10-03T10:00:00"), plan("old", "2026-10-01T10:00:00")];
  const { WorkPlanList } = load("chat/work/WorkPlanList.tsx");
  const view = await mount(WorkPlanList, { mode: "reviews", reloadKey: 0, selectedPlanId: "elsewhere", onOpenPlan: () => {},
    load: async () => ({ items: rows, next_cursor: "more", status_counts: { ready_for_review: 9 } }) });
  assert.match(text(view.root.findAllByType("tr")[1]), /NEW/);
  assert.doesNotMatch(text(view.root), /Next to review/);
  act(() => view.unmount());
});

test("a plan list that failed can be loaded again in place", async () => {
  let down = true;
  const { WorkPlanList } = load("chat/work/WorkPlanList.tsx");
  const loadPlans = async () => { if (down) throw new Error("plans unavailable"); return { items: [plan("a", "2026-10-01T10:00:00")], next_cursor: null, status_counts: {} }; };
  const view = await mount(WorkPlanList, { mode: "plans", reloadKey: 0, selectedPlanId: null, onOpenPlan: () => {}, load: loadPlans });
  assert.equal(text(view.root.findByProps({ role: "alert" })), "plans unavailable");
  down = false;
  await act(async () => { button(view, "Try again").props.onClick(); });
  await flush();
  assert.match(text(view.root), /Plan a/);
  act(() => view.unmount());
});

// ---- Epics -------------------------------------------------------------------------------------

test("a story that does not open keeps the epic and offers the retry on its own row", async () => {
  const story = (id) => ({ id, key: id.toUpperCase(), title: `Story ${id}`, lane: "open", reason: "", tasks: [], tasks_done: 0 });
  let down = true;
  const srv = server((url) => {
    if (url.endsWith("/progress")) return { status: 200, body: { epic: { id: "e1", key: "E1", title: "Epic" }, summary: { open: 2, total: 2 }, stories: [story("s1"), story("s2")] } };
    return down ? { status: 500, body: { detail: "down" } } : { status: 200, body: item("s1") };
  });
  const { WorkEpicsPage } = load("chat/work/WorkEpicsPage.tsx", { fetch: srv.fetch, performance });
  const opened = [];
  const view = await mount(WorkEpicsPage, { items: [item("e1", { issue_type: "epic" })], onOpenItem: (entry) => opened.push(entry.id) });
  const rows = () => byTestId(view, "work-epics-story");
  assert.match(text(rows()[0]), /No reason recorded/, "a lane without a recorded reason says so");
  await act(async () => { rows()[0].findAllByType("button")[0].props.onClick(); });
  await flush();
  assert.equal(rows().length, 2, "the stories stay");
  assert.match(text(rows()[0]), /could not be opened/);
  assert.doesNotMatch(text(rows()[1]), /could not be opened/);
  down = false;
  await act(async () => { rows()[0].findAll((node) => node.type === "button" && text(node) === "Try again")[0].props.onClick(); });
  await flush();
  assert.deepEqual(opened, ["s1"]);
  assert.doesNotMatch(text(view.root), /could not be opened/);
  act(() => view.unmount());
});

test("intakes with a problem come first and lead to the connectors; a preview runs once and keeps the page", async () => {
  const intakes = [intake("ok"), intake("failed", { last_run_status: "failed" }), intake("gone", { connection: { id: "c", name: "tracker", available: false } })];
  assert.deepEqual(problemIntakesFirst(intakes).map((entry) => entry.id), ["failed", "gone", "ok"]);
  let release;
  const held = new Promise((resolve) => { release = resolve; });
  const srv = server((url) => (url.endsWith("/runs") ? { status: 200, body: { runs: [] } } : { status: 200, body: { project_id: "w1", sources: [], intakes } }));
  const posts = [];
  const fetch = async (url, init = {}) => {
    if (init.method === "POST") { posts.push(String(url)); await held; }
    return srv.fetch(url, init);
  };
  const { WorkIntakePage } = load("chat/work/intake/WorkIntakePage.tsx", { fetch });
  const connectors = [];
  const view = await mount(WorkIntakePage, { workspaceId: "w1", workspaceName: "Example", onOpenConnectors: () => connectors.push(1) });
  const cards = () => byTestId(view, "intake-card");
  assert.match(text(cards()[0]), /Intake failed.*Last runfailed/i);
  const connect = cards()[1].findAll((node) => node.type === "button" && text(node) === "Open connectors");
  act(() => connect[0].props.onClick());
  assert.equal(connectors.length, 1);
  const preview = () => cards()[2].findAll((node) => node.type === "button" && /Preview/.test(text(node)))[0];
  await act(async () => { preview().props.onClick(); });
  assert.equal(preview().props["aria-disabled"], true, "busy, but still focusable");
  await act(async () => { preview().props.onClick(); });
  assert.equal(posts.length, 1, "the running preview cannot be started twice");
  await act(async () => { release(); });
  await flush();
  assert.equal(preview().props["aria-disabled"], undefined);
  assert.equal(cards().length, 3);
  assert.match(text(view.root), /nothing was written/);
  act(() => view.unmount());
});

test("every gap of the graph is in the list, reachable by a button; a linked pull request is no gap", async () => {
  const units = [unit("web"), unit("api", { pr_link: null, validation_commands: [], reviewer_policy: {} }), unit("lib", { pr_link: null })];
  const pullRequests = [{ id: "pr", change_unit_id: "lib", repository_slug: "repo-lib", pr_url: "https://scm.test/pr/7", pr_id: "7" }];
  assert.deepEqual(repositoryImpactRows(units, pullRequests).map((row) => row.gaps), [[], ["Pull request", "Tests", "Reviewers"], []]);

  const { RepositoryImpactMap } = load("chat/work/RepositoryImpactMap.tsx");
  const view = await mount(RepositoryImpactMap, { itemKey: "A-1", changeUnits: units, pullRequests });
  const nodes = () => byTestId(view, "work-impact-node");
  const listed = () => byTestId(view, "work-impact-unit");
  assert.equal(nodes().length, 3);
  assert.match(text(nodes()[1]), /repo-api.*3 gaps/);
  await act(async () => { view.root.findAll((node) => node.type === "button" && /^Gaps/.test(text(node)))[0].props.onClick(); });
  assert.equal(nodes().length, 1);
  assert.equal(listed().length, 1);
  assert.match(text(listed()[0]), /Missing: Pull request, Tests, Reviewers/);
  act(() => nodes()[0].props.onClick());
  assert.equal(nodes()[0].props["aria-pressed"], true);
  assert.equal(listed()[0].props["data-selected"], true);
  act(() => view.unmount());
});
