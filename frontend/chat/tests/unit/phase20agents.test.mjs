import { assert, test, h, byId, loadModule, noop, tick, act, flush, load, render, text, workspaceFirst, filterCheckResults, linkedWorkflowId, orderCheckResults, orderedOutcomes, workflowIdsByKey, activeFilterLabels, activeFirst, readCheckResults, readWorkflowsOverview, coreFirst, filterFlows, orderFlows, ADMIN, button, labelled, click, pick, show, browser, agentsCtx, FLOWS, workflowsPage, RESULTS, checksPage, checksJson, setupPage, values, flow, flowsPage, settle, SHEET } from "./phase20agentsSupport.mjs";

test("Workspace agents come before built-in ones, each group in its own order", () => {
  const rows = [{ name: "b1", builtin: true }, { name: "w1", builtin: false }, { name: "b2", builtin: true }, { name: "w2", builtin: false }];
  assert.deepEqual(workspaceFirst(rows).map((row) => row.name), ["w1", "w2", "b1", "b2"]);
});

test("agents: a failed overview says so with Reload and never shows use as zero", async () => {
  let fail = true;
  const ok = agentsCtx().readJson;
  const ctx = agentsCtx({ readJson: async () => { if (fail) throw new Error("Overview refused"); return ok(); } });
  const { AgentsOverviewPage } = loadModule(`${ADMIN}agentsTab/AgentsOverviewPage.tsx`);
  const view = await show(AgentsOverviewPage, { ctx });
  assert.match(text(byId(view.root, "agents-overview-error")[0]), /Overview refused/);
  const used = () => byId(view.root, "agent-row-a-2")[0].findAll((node) => node.type === "td" && node.props["data-l"] === "Used").map(text)[0];
  assert.equal(used(), "–");
  fail = false;
  await click(button(view.root, "Reload"));
  assert.equal(byId(view.root, "agents-overview-error").length, 0);
  assert.equal(used(), "0");
});

test("agents: a built-in agent without a page is labelled and is neither clickable nor focusable", async () => {
  const { AgentsOverviewPage } = loadModule(`${ADMIN}agentsTab/AgentsOverviewPage.tsx`);
  const view = await show(AgentsOverviewPage, { ctx: agentsCtx() });
  const rows = view.root.findAll((node) => node.type === "tr" && /Worker/.test(text(node)));
  assert.equal(rows.length, 1);
  assert.deepEqual([rows[0].props.onClick, rows[0].props.tabIndex], [undefined, undefined]);
  assert.match(text(rows[0]), /No settings page/);
});

test("agents: the search survives opening an agent; an agent link opens its agent and the address follows", async () => {
  const { location, globals } = browser("?area=workflows&tab=agents&agent_id=a-2");
  const { AdminAgentsTab } = loadModule(`${ADMIN}AdminAgentsTab.tsx`, { globals, stubs: {
    "/AgentWorkspacePage": { AgentWorkspacePage: ({ agent, onBack }) => h("article", null, agent.name, h("button", { onClick: onBack }, "Back")) },
    "/AgentFormPanel": { AgentFormPanel: () => null },
  } });
  let selected = null;
  let view;
  const ctx = () => agentsCtx({ selectedAgentPanelId: selected, setSelectedAgentPanelId: select });
  const redraw = () => act(async () => { view.update(h(AdminAgentsTab, { ctx: ctx() })); });
  const select = (id) => { selected = id; };
  view = await show(AdminAgentsTab, { ctx: ctx() });
  assert.equal(selected, "a-2", "the link's agent is opened");
  await redraw();
  assert.match(location.search, /agent_id=a-2/);
  await click(button(view.root, "Back"));
  await redraw();
  await tick();
  assert.doesNotMatch(location.search, /agent_id/, "the list's address names no agent");
  await pick(labelled(view.root, "Search agents"), "writ");
  await click(byId(view.root, "agent-row-a-1")[0]);
  await redraw();
  assert.match(location.search, /agent_id=a-1/);
  await click(button(view.root, "Back"));
  await redraw();
  assert.equal(labelled(view.root, "Search agents").props.value, "writ");
});

test("workflows that are on come first; the active filters are named", () => {
  assert.deepEqual(activeFirst(readWorkflowsOverview(FLOWS)).flows.map((row) => row.key), ["bug-fix", "old-one"]);
  assert.deepEqual(activeFilterLabels({ query: " bug ", capability: "read_only", scope: "global", showTestFlows: true }),
    ["Search “bug”", "Read-only", "Global only", "Test flows shown"]);
  assert.deepEqual(activeFilterLabels({ query: "", capability: "", scope: "all" }), []);
});

test("workflows: search, scroll and row focus are back after the designer; no match offers a reset", async () => {
  const body = { scrollTop: 240 };
  const focused = [];
  const page = browser("", (selector) => (selector === ".admin-panel__body" ? body : { focus: () => focused.push(selector) }));
  const WorkflowsPage = workflowsPage(page);
  const props = { view: "list", readJson: async () => FLOWS };
  const first = await show(WorkflowsPage, props);
  await pick(labelled(first.root, "Search workflows"), "bug");
  await click(byId(first.root, "workflow-row-bug-fix")[0]);
  await act(async () => { first.unmount(); });
  Object.assign(page.location, { search: "", href: "http://localhost/chat" });
  body.scrollTop = 0;
  const back = await show(WorkflowsPage, props);
  assert.equal(labelled(back.root, "Search workflows").props.value, "bug");
  assert.equal(body.scrollTop, 240);
  assert.deepEqual(focused, ['[data-testid="workflow-row-bug-fix"]']);
  await pick(labelled(back.root, "Search workflows"), "nothing like this");
  assert.match(text(byId(back.root, "active-filters")[0]), /0 of 2 workflows.*nothing like this/);
  await click(button(back.root, "Reset filters"));
  assert.equal(labelled(back.root, "Search workflows").props.value, "");
  assert.equal(byId(back.root, "active-filters").length, 0);
  assert.equal(byId(back.root, "workflow-row-old-one").length, 1);
});

test("workflows: a failed load offers Reload instead of an empty list", async () => {
  let fail = true;
  const readJson = async () => { if (fail) throw new Error("List refused"); return FLOWS; };
  const view = await show(workflowsPage(browser()), { view: "list", readJson });
  assert.match(text(view.root), /List refused/);
  assert.doesNotMatch(text(view.root), /No workflow/);
  fail = false;
  await click(button(view.root, "Reload"));
  assert.equal(byId(view.root, "workflow-row-bug-fix").length, 1);
});

test("check results: blocked first, then the newest; filters combine; the blocking failure leads", () => {
  const rows = readCheckResults(RESULTS);
  assert.deepEqual(orderCheckResults(rows).map((row) => row.id), ["r3", "r2", "r1"]);
  assert.deepEqual(filterCheckResults(rows, { state: "stop_blocked", workflow: "", runtime: "octryx_claude" }).map((row) => row.id), ["r2"]);
  assert.deepEqual(orderedOutcomes(rows[1]).map((check) => check.type), ["tool_called", "judge", "citations_present"]);
});

test("check results: a workflow is linked only when its key names exactly one; a phase leads to its workflow", () => {
  const ids = workflowIdsByKey([{ key: "bug-fix", flowId: "f1" }, { key: "twice", flowId: "f2" }, { key: "twice", flowId: "f3" }]);
  assert.equal(linkedWorkflowId(ids, "bug-fix#build"), "f1");
  assert.equal(linkedWorkflowId(ids, "twice"), null);
  assert.equal(linkedWorkflowId(ids, "gone"), null);
});

test("check results: one click on a blocked row shows its reason, its definition and its session", async () => {
  const view = await show(checksPage(), { readJson: checksJson(RESULTS) });
  let focus = 0;
  await click(byId(view.root, "check-row-r2")[0], { currentTarget: { querySelector: () => ({ focus: () => { focus += 1; } }) } });
  assert.equal(focus, 1, "closing the panel returns to the row's button");
  const panel = byId(view.root, "check-result-panel")[0];
  assert.match(text(panel), /Evidence retrieved.*No search was run\./s);
  const links = panel.findAll((node) => node.type === "a").map((node) => [text(node), node.props.href]);
  assert.deepEqual(links, [
    ["Open session", "/chat?session_id=s%202"],
    ["Open workflow definition", "/chat?area=workflows&tab=workflowDesigner&view=canvas&phased=f1"],
  ]);
  await click(byId(view.root, "check-result-panel-close")[0]);
  assert.equal(byId(view.root, "check-result-panel").length, 0);
});

test("check results: filters reset, the empty page explains itself and a failure offers Reload", async () => {
  const view = await show(checksPage(), { readJson: checksJson(RESULTS) });
  assert.match(text(view.root), /after each workflow turn\. If a blocking check fails, chat tries one repair, then shows "Not verified"; octryx-claude blocks Stop with the reason\./);
  await click(byId(view.root, "check-state-passed")[0]);
  assert.deepEqual(byId(view.root, "check-results")[0].findAll((node) => /^check-row-/.test(node.props["data-testid"] ?? ""))
    .map((node) => node.props["data-testid"]), ["check-row-r1"]);
  await pick(labelled(view.root, "Runtime"), "replay");
  assert.match(text(byId(view.root, "active-filters")[0]), /0 of 3 results/);
  await click(button(view.root, "Reset filters"));
  assert.equal(byId(view.root, "check-results")[0].findAll((node) => node.type === "tr").length, 4);
  const empty = await show(checksPage(), { readJson: checksJson({ results: [] }) });
  assert.match(text(empty.root), /Results appear here after a turn runs a workflow that has checks/);
  const failed = await show(checksPage(), { readJson: async () => { throw new Error("Results refused"); } });
  assert.match(text(failed.root), /Results refused/);
  assert.doesNotMatch(text(failed.root), /Results appear here/);
  assert.ok(button(failed.root, "Reload"));
});

test("effective setup: a changed selection drops the old result, and a late answer never replaces a newer one", async () => {
  const { state, EffectiveSetupPage } = setupPage();
  const view = await show(EffectiveSetupPage);
  assert.match(text(view.root), /for-nobody/);
  let release;
  state.hold = new Promise((resolve) => { release = resolve; });
  await pick(view.root.findAllByType("select")[1], "u-1");
  assert.doesNotMatch(text(view.root), /for-nobody/);
  state.hold = null;
  await pick(view.root.findAllByType("select")[2], "a-1");
  assert.match(text(view.root), /for-coder/);
  release();
  await tick();
  assert.match(text(view.root), /for-coder/);
  assert.match(text(byId(view.root, "effective-setup-scope")[0]), /No Workspace.*dana.*Coder.*Automatic/);
});

test("effective setup: a failure keeps the four choices and offers Reload; coming back restores them", async () => {
  const { state, EffectiveSetupPage } = setupPage();
  const view = await show(EffectiveSetupPage);
  await pick(view.root.findAllByType("select")[0], "p-1");
  await pick(view.root.findAllByType("select")[1], "u-1");
  await pick(view.root.findAllByType("select")[2], "a-1");
  state.fail = true;
  await pick(view.root.findAllByType("select")[3], "bug-fix");
  assert.deepEqual(values(view), ["p-1", "u-1", "a-1", "bug-fix"]);
  assert.equal(byId(view.root, "effective-setup-parts").length, 0);
  state.fail = false;
  await click(button(view.root, "Reload"));
  assert.match(text(view.root), /for-coder/);
  await act(async () => { view.unmount(); });
  assert.deepEqual(values(await show(EffectiveSetupPage)), ["p-1", "u-1", "a-1", "bug-fix"]);
});

// --- Tools ----------------------------------------------------------------------------------------------------------

test("tools: core tools lead, the count is the rows shown and the filters reset together", async () => {
  const tools = [{ name: "late", is_core: false }, { name: "first", is_core: true }];
  assert.deepEqual(coreFirst(tools).map((tool) => tool.name), ["first", "late"]);
  const searches = [];
  const { AdminToolCatalogTab } = loadModule(`${ADMIN}AdminToolCatalogTab.tsx`, { stubs: {
    "/AdminDefaultToolSetsSection": { AdminDefaultToolSetsSection: () => null }, "/AreaPurpose": { AreaPurpose: () => null } } });
  const view = await show(AdminToolCatalogTab, { ctx: { toolCatalog: tools, filteredToolCatalog: tools, connectorCatalogSearch: "",
    setConnectorCatalogSearch: (value) => searches.push(value) } });
  await pick(labelled(view.root, "Filter tool source"), "mcp");
  assert.match(text(view.root), /Tools \(0\/2\)/);
  assert.match(text(byId(view.root, "active-filters")[0]), /0 of 2 tools.*MCP/);
  await click(button(view.root, "Reset filters"));
  assert.deepEqual(searches, [""]);
  assert.match(text(view.root), /Tools \(2\/2\)/);
  assert.equal(view.root.findAllByType("tr").length, 3);
});

test("flows: the next run comes first, paused flows last, and the filter splits them", () => {
  const flows = [{ id: "p", active: false, nextRunAt: null }, { id: "n", active: true, nextRunAt: null },
    { id: "b", active: true, nextRunAt: "2026-12-30T08:00:00Z" }, { id: "a", active: true, nextRunAt: "2026-12-29T08:00:00Z" }];
  assert.deepEqual(orderFlows(flows).map((item) => item.id), ["a", "b", "n", "p"]);
  assert.deepEqual(filterFlows(flows, "paused").map((item) => item.id), ["p"]);
  assert.equal(filterFlows(flows, "all").length, 4);
});

test("flows: a failed list offers Reload, not an empty Workspace; missing sources are not called unconnected", async () => {
  let fail = true;
  const WorkFlowsPage = flowsPage(async (path) => {
    if (fail && (/team-flows\?/.test(path) || /\/sources/.test(path))) throw new Error("Flows refused");
    return path.includes("/sources") ? { sources: [] } : { flows: [flow("Daily", { runs: [{ id: "r", status: "completed", session_id: "s1" }] })] };
  });
  const view = await render(WorkFlowsPage, { workspaceId: "w1" });
  assert.match(text(view.root), /Flows refused/);
  assert.doesNotMatch(text(view.root), /No flow yet|No source is connected|Loading the flows/);
  fail = false;
  await act(async () => button(view.root, "Reload").props.onClick());
  await flush();
  assert.doesNotMatch(text(view.root), /Flows refused/);
  assert.equal(text(view.root.findByProps({ "data-testid": "work-flows-run-link" })), "Open the session");
  await act(async () => labelled(view.root, "Show flows").props.onChange({ target: { value: "paused" } }));
  assert.match(text(view.root), /No paused flow/);
  await act(async () => button(view.root, "Show all flows").props.onClick());
  assert.equal(view.root.findAllByProps({ "data-testid": "work-flows-row" }).length, 1);
  act(() => view.unmount());
});

test("flows: the flow just made is marked, and another Workspace's late answer is ignored", async () => {
  let release;
  const held = new Promise((resolve) => { release = resolve; });
  const WorkFlowsPage = flowsPage(async (path, init) => {
    if (init?.method === "POST") return { flow: flow("Made") };
    if (path.includes("/sources")) return { sources: [{ key: "jira", title: "Jira", bound: true }] };
    if (/team-flows\?workspace_id=w1/.test(path)) { await held; return { flows: [flow("Foreign")] }; }
    return { flows: [flow("Other"), flow("Made")] };
  });
  const view = await render(WorkFlowsPage, { workspaceId: "w1" });
  await act(async () => { view.update(h(WorkFlowsPage, { workspaceId: "w2" })); });
  await flush();
  release();
  await flush();
  assert.doesNotMatch(text(view.root), /Foreign/);
  const form = view.root.findByProps({ "data-testid": "work-flows-new" });
  await act(async () => form.findByProps({ type: "checkbox", checked: false }).props.onChange());
  await act(async () => button(form, "Make the flow").props.onClick());
  await flush();
  const marked = view.root.findAll((node) => node.props["data-testid"] === "work-flows-row" && /--new/.test(node.props.className));
  assert.deepEqual(marked.map((node) => text(node.findByType("strong"))), ["Made"]);
  act(() => view.unmount());
});

test("phone: a failed search says so with Reload and is never 'No open Work item'", async () => {
  let fail = true;
  const loadTasks = async () => { if (fail) throw new Error("offline"); return { items: [{ id: "i1", source_key: "OPS-1", title: "Fix it" }] }; };
  const { StartRunSheet } = load("mobile/StartRunSheet.tsx", { ...SHEET, mobileApi: { loadTasks } });
  const view = await render(StartRunSheet, { workspace: "w1", workspaces: {}, onClose: noop, onStarted: noop });
  await settle();
  assert.match(text(view.root.findByProps({ role: "alert" })), /could not be loaded/);
  assert.doesNotMatch(text(view.root), /No open Work item/);
  assert.equal(view.root.findAllByProps({ "data-testid": "run-start" }).length, 0);
  fail = false;
  await act(async () => button(view.root, "Reload").props.onClick());
  await settle();
  assert.match(text(view.root), /OPS-1 · Fix it/);
  act(() => view.unmount());
});
