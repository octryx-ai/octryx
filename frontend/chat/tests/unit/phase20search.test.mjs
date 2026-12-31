import { assert, test, createElement, TestRenderer, act, byTestId, server, text, tick, entityLookupScope, exploreEntityHref, matchReason, relatedEntities, searchScopeText, activeFacetCount, applyFacets, facetOptions, NO_FACETS, sourceState, readExploreState, filterSources, lineageOf, readMemoryView, visibleMemories, withMemoryView, load, button, press, hit, fact, mountSearch, connector, run, website, memory } from "./phase20searchSupport.mjs";

test("the scope, the match reason and the entity scope are worded from what was sent, never guessed", () => {
  assert.equal(searchScopeText({ mode: "hybrid", products: [], version: null }),
    "This workspace and knowledge shared with it · All products · Keywords and meaning");
  assert.equal(searchScopeText({ mode: "lexical", products: ["billing"], version: "2.0" }),
    "This workspace and knowledge shared with it · billing 2.0 · Keywords only");
  assert.equal(matchReason(hit("a"), ["rotate", "vault"]), "Found by keywords and similar meaning; contains “rotate”");
  assert.equal(matchReason(hit("a", { found_by: [] }), ["rotate"]), "");
  assert.equal(matchReason({ ...hit("a"), found_by: undefined }, []), "", "an older answer without the field claims nothing");
  assert.deepEqual(entityLookupScope({ mode: "hybrid", products: ["billing"], version: "2.0" }, []), { product: "billing", version: "2.0" });
  assert.deepEqual(entityLookupScope(null, [hit("a"), hit("b", { products: ["ledger"], version: "3" })]), { product: "ledger", version: "3" });
  assert.equal(entityLookupScope(null, [hit("a")]), null);
  assert.equal(entityLookupScope({ mode: "hybrid", products: ["billing"], version: null }, [hit("b", { products: ["ledger"], version: "3" })]), null,
    "never a product outside the chosen scope");
});

test("entities come only from relationships with a source, and link to Explore", () => {
  const entities = relatedEntities([fact("Billing", "Ledger"), fact("billing", "Vault"), fact("Ghost", "None", { citation: "" })]);
  assert.deepEqual(entities.map((entry) => entry.name), ["Billing", "Ledger", "Vault"]);
  assert.equal(entities[0].fact.object, "Ledger", "each entity carries the relationship it was found in");
  const url = new URL(exploreEntityHref("https://app.test/chat?area=knowledge&tab=knowledgeLibrary&q=x&explore_type=OLD", "w1", "Billing"));
  assert.equal(url.searchParams.get("tab"), "knowledgeRelationships");
  assert.equal(url.searchParams.get("workspace_id"), "w1");
  assert.equal(url.searchParams.has("q"), false);
  assert.deepEqual(readExploreState(url.search), { text: "", type: "", origin: "", entity: "Billing" });
});

test("results narrow by product as well as by source", () => {
  const hits = [hit("a", { products: ["billing"] }), hit("b", { products: ["ledger", "billing"] }), hit("c")];
  assert.deepEqual(facetOptions(hits).products.map((entry) => [entry.value, entry.count]), [["billing", 2], ["ledger", 1]]);
  const facets = { ...NO_FACETS, products: ["ledger"] };
  assert.deepEqual(applyFacets(hits, facets).map((entry) => entry.evidence_key), ["b"]);
  assert.equal(activeFacetCount(facets), 1);
});

test("the scope is visible before the search and a later change is marked until it is searched", async () => {
  const page = await mountSearch({ search: () => ({ status: 200, body: { evidence: [hit("a")] } }) });
  const scope = () => text(byTestId(page.view, "search-scope")[0]);
  assert.match(scope(), /This workspace and knowledge shared with it · All products/);
  const change = button(page.view, "Change scope");
  assert.equal(change.props["aria-expanded"], false);
  await press(change);
  const options = page.view.root.findByProps({ id: change.props["aria-controls"] });
  assert.equal(options.props.hidden, false);
  page.type("credentials");
  await page.submit();
  assert.match(text(byTestId(page.view, "search-result-scope")[0]), /All products/);
  assert.equal(byTestId(page.view, "search-scope-pending").length, 0);
  act(() => options.findAllByType("input")[0].props.onChange({ target: { value: "billing" } }));
  assert.match(scope(), /billing/);
  assert.equal(byTestId(page.view, "search-scope-pending").length, 1);
  assert.match(text(byTestId(page.view, "search-result-scope")[0]), /All products/, "the results keep the scope they were found in");
  act(() => page.view.unmount());
});

test("an empty scoped search keeps the query and widens on request", async () => {
  const page = await mountSearch({ search: () => ({ status: 200, body: { evidence: [] } }) });
  await press(button(page.view, "Change scope"));
  act(() => page.view.root.findByType("form").findAllByType("input")[1].props.onChange({ target: { value: "billing" } }));
  page.type("credentials");
  await page.submit();
  assert.equal(page.input().props.value, "credentials");
  await press(byTestId(page.view, "search-reset-scope")[0]);
  await tick();
  assert.deepEqual(page.searches().map((body) => [body.query_text, body.products]), [["credentials", ["billing"]], ["credentials", null]]);
  assert.equal(byTestId(page.view, "search-reset-scope").length, 0, "nothing left to widen");
  act(() => page.view.unmount());
});

test("a failed search says why and repeats the same request", async () => {
  let fail = true;
  const page = await mountSearch({ search: () => (fail ? { status: 500, body: { detail: "Index offline" } }
    : { status: 200, body: { evidence: [hit("a")] } }) });
  page.type("credentials");
  await page.submit();
  assert.equal(text(page.view.root.findByProps({ role: "alert" })), "Index offline");
  assert.equal(page.input().props.value, "credentials");
  fail = false;
  page.type("something else");
  await press(byTestId(page.view, "search-retry")[0]);
  await tick();
  assert.deepEqual(page.searches().map((body) => body.query_text), ["credentials", "credentials"]);
  assert.equal(page.view.root.findAllByProps({ role: "alert" }).length, 0);
  act(() => page.view.unmount());
});

test("opening and closing a hit keeps the query and filters; the hit says why it was found", async () => {
  const evidence = [hit("a", { products: ["billing"] }), hit("b", { products: ["ledger"] })];
  const page = await mountSearch({ search: () => ({ status: 200, body: { evidence } }) });
  page.type("credentials");
  await page.submit();
  assert.match(text(byTestId(page.view, "search-why")[0]), /Found by keywords and similar meaning/);
  assert.equal(byTestId(page.view, "search-filters").length, 0, "the filters open on request");
  await press(byTestId(page.view, "search-filters-toggle")[0]);
  const box = () => byTestId(page.view, "search-filters")[0].findAllByType("input")[1];
  act(() => box().props.onChange());
  assert.equal(page.view.root.findAllByType("article").length, 1);
  await press(button(page.view, "Preview"));
  assert.match(text(byTestId(page.view, "search-preview")[0]), /Found by keywords/);
  await press(byTestId(page.view, "search-preview-close")[0]);
  assert.equal(page.input().props.value, "credentials");
  assert.equal(box().props.checked, true);
  assert.equal(page.view.root.findAllByType("article").length, 1);
  act(() => page.view.unmount());
});

test("entity links are looked up on request, apart from the text hits, and fail on their own", async () => {
  let status = 500;
  const page = await mountSearch({
    search: () => ({ status: 200, body: { evidence: [hit("a", { products: ["billing"], version: "2.0" })] } }),
    changes: () => (status === 500 ? { status, body: { detail: "Graph offline" } }
      : { status, body: { state: "ok", versions: [], episodes: 1, facts: [fact("Billing", "Ledger")] } }),
  });
  page.type("credentials");
  await page.submit();
  const section = () => byTestId(page.view, "search-entities")[0];
  assert.equal(page.srv.calls.filter((call) => call.url.endsWith("/changes")).length, 0);
  await press(section().findByType("button"));
  await tick();
  assert.match(text(section()), /Graph offline/);
  assert.equal(page.view.root.findAllByType("article").length, 1, "the text hits stay");
  status = 200;
  await press(section().findByType("button"));
  await tick();
  const links = section().findAllByType("a");
  assert.deepEqual(links.map(text), ["Billing", "Ledger"]);
  assert.match(links[0].props.href, /explore_entity=Billing/);
  assert.match(text(section()), /Billing requires Ledger.*Guide/);
  assert.deepEqual(page.srv.calls.filter((call) => call.url.endsWith("/changes")).at(-1).body,
    { product: "billing", to_version: "2.0", changes_only: false, limit: 20, query: "credentials" });
  act(() => page.view.unmount());
});

test("a partly failed run is never a success and names a recorded reason", () => {
  const failed = [{ external_id: "OPS-1", title: "Login", outcome: "failed", reason: "limit_exceeded" }];
  const partial = sourceState(connector("a", { last_run: run("completed", { created: 3, failed: 1 }, failed) }));
  assert.equal(partial.word, "Needs attention");
  assert.match(partial.reason, /For example: the item is larger than the size limit\.$/);
  const budget = sourceState(connector("a", { last_run: run("budget_exhausted", { created: 3, failed: 2 }) }));
  assert.equal(budget.word, "Needs attention");
  assert.match(budget.reason, /2 failed issues/);
  assert.equal(sourceState(connector("a", { last_run: run("budget_exhausted", { created: 3 }) })).word, "Up to date");
});

test("sources with a problem come first and narrow by kind and state; a selected source stays visible", () => {
  const bad = connector("bad", { last_run: run("failed", {}) });
  const wiki = connector("wiki", { kind: "confluence" });
  const list = [connector("ok"), wiki, bad];
  const wordOf = (entry) => sourceState(entry).word;
  const keys = (filter, selected = null) => filterSources(list, filter, wordOf, selected).map((entry) => entry.connector_key);
  assert.deepEqual(keys({ kind: "", state: "" }), ["bad", "ok", "wiki"]);
  assert.deepEqual(keys({ kind: "confluence", state: "" }), ["wiki"]);
  assert.deepEqual(keys({ kind: "", state: "Needs attention" }), ["bad"]);
  assert.deepEqual(keys({ kind: "", state: "Needs attention" }, "ok"), ["bad", "ok"], "a source just saved is not filtered away");
});

test("the source list shows the reason in the row and filters it; the run lists its affected items", () => {
  const { KnowledgeSourceList } = load("admin/components/workspaceKnowledge/sources/KnowledgeSourceList.tsx");
  const noop = () => {};
  const actions = { onRun: noop, onShow: noop, onEdit: noop, onToggle: noop, onReleases: noop, onDelete: noop, onOpenUploads: noop };
  const bad = connector("bad", { last_run: run("failed", {}, undefined) });
  bad.last_run.reason = "source_unavailable";
  let view;
  act(() => { view = TestRenderer.create(createElement(KnowledgeSourceList, {
    connectors: [connector("ok"), bad], selectedKey: null, busy: false, runningKey: null, mayAuthor: false, actions })); });
  const rows = () => view.root.findAll((node) => node.type === "tr" && node.props["data-row-key"]).map((node) => node.props["data-row-key"]);
  assert.deepEqual(rows(), ["bad", "ok", "__uploads"]);
  assert.equal(text(byTestId(view, "source-row-reason")[0]), "The source system is unavailable.");
  act(() => byTestId(view, "sources-filter-state")[0].props.onChange({ target: { value: "Paused" } }));
  assert.deepEqual(rows(), []);
  act(() => view.update(createElement(KnowledgeSourceList, {
    connectors: [connector("ok")], selectedKey: null, busy: false, runningKey: null, mayAuthor: false, actions })));
  act(() => button(view, "Reset filters").props.onClick());
  assert.deepEqual(rows(), ["ok", "__uploads"]);
  act(() => view.unmount());

  const { KnowledgeConnectorRun } = load("admin/components/workspaceKnowledge/KnowledgeConnectorRun.tsx");
  const outcomes = [{ external_id: "OPS-1", title: "Login", outcome: "failed", reason: "limit_exceeded" },
    { external_id: "OPS-2", title: "Logout", outcome: "created", reason: null }];
  act(() => { view = TestRenderer.create(createElement(KnowledgeConnectorRun, { connectorKey: "bad", kind: "jira",
    run: run("completed", { created: 1, failed: 1 }, outcomes) })); });
  const affected = text(byTestId(view, "run-affected-items")[0]);
  assert.match(affected, /Login.*larger than the size limit/);
  assert.doesNotMatch(affected, /Logout/);
  act(() => view.unmount());
});

test("research websites: open proposals first, a decision updates table and panel, a failed check can be repeated beside the mode", async () => {
  let sources = [website("known", "trusted"), website("fresh", "proposed")];
  let healthy = false;
  const srv = server((call) => {
    if (call.url.endsWith("/canary")) return { status: 200, body: { provider: "tavily", healthy, reason: "quota_reached" } };
    if (call.method === "PATCH") sources = sources.map((entry) => (call.url.endsWith(entry.id) ? { ...entry, state: call.body.state } : entry));
    return { status: 200, body: { mode: "open", blocklist_version: "1", may_edit_platform: false, sources,
      provider: { name: "tavily", state: "ok", quarantine_reason: null, data_policy_class: null } } };
  });
  const { KnowledgeResearchSourcesPanel } = load("chat/knowledge/KnowledgeResearchSourcesPanel.tsx", { fetch: srv.fetch });
  let view;
  await act(async () => { view = TestRenderer.create(createElement(KnowledgeResearchSourcesPanel, { workspaceId: "w1", mayAuthor: true })); });
  await tick();
  const row = (id) => view.root.find((node) => node.type === "tr" && node.props["data-row-key"] === id);
  assert.deepEqual(view.root.findAll((node) => node.type === "tr" && node.props["data-row-key"]).map((node) => node.props["data-row-key"]),
    ["fresh", "known"]);
  act(() => row("fresh").props.onClick());
  await press(byTestId(view, "research-website-blocked")[0]);
  await tick();
  assert.match(text(row("fresh")), /Blocked/);
  assert.match(text(byTestId(view, "research-website-panel")[0]), /Blocked/);

  await press(button(view, "Check provider"));
  await tick();
  const problem = () => byTestId(view, "research-provider-problem")[0];
  assert.match(text(problem()), /Provider check failed: quota reached\./);
  healthy = true;
  await press(problem().findByType("button"));
  await tick();
  assert.equal(problem(), undefined);
  assert.match(text(view.root), /Provider check passed/);
  act(() => view.unmount());
});

test("decision history: newest first, filtered by state, each version linked both ways", () => {
  const items = [memory("old", { state: "superseded", created_at: "2026-10-01T10:00:00Z" }),
    memory("new", { supersedes_id: "old", created_at: "2026-11-01T10:00:00Z" })];
  assert.deepEqual(visibleMemories(items, "").map((item) => item.id), ["new", "old"]);
  assert.deepEqual(visibleMemories(items, "superseded").map((item) => item.id), ["old"]);
  assert.equal(lineageOf(items[0], items).successor.id, "new");
  assert.equal(lineageOf(items[1], items).predecessor.id, "old");
  assert.deepEqual(lineageOf(items[1], [items[1]]), { predecessor: null, successor: null, predecessorHidden: true });
  const href = withMemoryView("https://app.test/chat?area=knowledge", { state: "superseded", history: true, item: "old" });
  assert.deepEqual(readMemoryView(new URL(href).search), { state: "superseded", history: true, item: "old" });
  assert.equal(withMemoryView(href, { state: "", history: false, item: "" }), "https://app.test/chat?area=knowledge");
});

test("decision history: the address restores filter and entry; memories are named as no source evidence", async () => {
  const items = [memory("old", { state: "superseded", session_link: "/chat/s1" }), memory("new", { supersedes_id: "old" })];
  const srv = server((call) => ({ status: 200, body: call.url.includes("/feedback") ? { items: [], by_workflow: [], by_aspect: [], total: 0 }
    : { workspace_id: "w1", may_author: false, automatic_capture: false, items } }));
  const replaced = [];
  const search = "?memory_history=1&memory_state=superseded&memory_item=old";
  const { KnowledgeMemoryPanel } = load("admin/components/workspaceKnowledge/KnowledgeMemoryPanel.tsx", { fetch: srv.fetch, window: {
    location: { origin: "http://localhost", search, href: `http://localhost/chat${search}` }, confirm: () => true,
    history: { state: null, replaceState: (_state, _title, url) => replaced.push(url) },
  } });
  let view;
  await act(async () => { view = TestRenderer.create(createElement(KnowledgeMemoryPanel, { workspaceId: "w1" })); });
  await tick();
  assert.match(srv.calls[0].url, /include_history=true/);
  const rows = () => view.root.findByType("tbody").findAllByType("tr");
  assert.equal(rows().length, 1);
  assert.equal(rows()[0].props["aria-current"], "true");
  assert.match(text(view.root), /not source evidence: answers show them as “from session of …”, never as a cited source\./);
  assert.match(text(view.root), /inferred by the agent, shown as unconfirmed/);
  assert.doesNotMatch(text(view.root), /Memories come from sessions/);
  const successor = byTestId(view, "memory-successor")[0];
  assert.match(text(successor), /Decision new/);
  await press(successor);
  assert.equal(rows().length, 2, "a target outside the filter is shown");
  assert.match(replaced.at(-1), /memory_item=new/);
  act(() => view.unmount());
});
