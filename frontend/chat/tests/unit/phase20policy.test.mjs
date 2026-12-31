import assert from "node:assert/strict";
import { test } from "node:test";
import { createElement } from "react";

import { NO_FILTERS, readPolicyView } from "../../src/features/policyEngine/policyCatalogModel.ts";
import { matrixRows } from "../../src/admin/components/dataClassification/classificationMatrixRows.ts";
import { createAsync, includesAll, noop, plain } from "./adminGuardRenderers.mjs";
import { loadStubbed, stubs } from "./adminGuardStubLoader.mjs";
import { act, byTestId, change, click, load, render, server, text, tick } from "./settingsRenderHarness.mjs";

const COMPONENTS = "admin/components";
const ok = (body) => ({ status: 200, body });
const rowIds = (view, prefix) => view.root.findAll((node) => node.type === "tr" && String(node.props["data-testid"] ?? "").startsWith(prefix))
  .map((node) => node.props["data-testid"].slice(prefix.length));

// One admin session: the pages share the one-shot section and the way back, like the app's modules.
function session() {
  const opened = [];
  const mocks = {
    "/adminPageSection": load("admin/config/adminPageSection.ts"),
    "/overviewReturn": load(`${COMPONENTS}/modelsOverview/overviewReturn.ts`),
    "/adminNavigation": { useAdminNavigation: () => ({ openAdminTab: (tab) => opened.push(tab) }) },
  };
  const selectors = [];
  const document = { addEventListener() {}, removeEventListener() {}, activeElement: null,
    querySelector: (selector) => { selectors.push(selector); return { scrollIntoView() {}, focus() {} }; } };
  const open = (file, name, srv, props = {}, stubbed = []) => createAsync(createElement(
    loadStubbed(`${COMPONENTS}/${file}`, stubbed, { fetch: srv.fetch, Intl, document }, mocks)[name], props));
  return { opened, mocks, selectors, open };
}

const overviewModel = (key, label, provider, patch = {}) => ({ key, label, provider, price_in: 1, price_out: 2, cost_source: null,
  available_in: 2, off_in: [], default_in: [], platform_default: false, ...patch });
const OVERVIEW = {
  workspaces: 2, platform_default: "Alpha",
  providers: [
    { id: "p1", name: "Cloud", driver: "cloud", endpoint: null, state: "connected", error: null, models_found: 3, models_on: 3, loaded_at: null },
    { id: "p2", name: "Gateway", driver: "gateway", endpoint: null, state: "failing", error: "Connection refused", models_found: 1, models_on: 1, loaded_at: null },
  ],
  models: [overviewModel("a", "Alpha", "Cloud", { platform_default: true }), overviewModel("b", "Beta", "Cloud", { price_in: null, price_out: null }),
    overviewModel("c", "Gamma", "Gateway"), overviewModel("d", "Delta", "Cloud", { price_in: null, price_out: null, cost_source: "governed_free" })],
};

test("overview: problems come first, a fix opens the owning entry, and the way back restores filter and row", async () => {
  const app = session();
  const srv = server(() => ok(OVERVIEW));
  const view = await app.open("modelsOverview/AdminModelsOverview.tsx", "AdminModelsOverview", srv);
  const page = text(view.root);
  assert.ok(page.indexOf("Connection refused") < page.indexOf("Add or edit providers"), "the problem stands above the providers");
  includesAll(text(byTestId(view, "overview-problems")[0]), ["2 problems", "Gateway", "Beta has no price"]);
  assert.doesNotMatch(text(byTestId(view, "overview-problems")[0]), /Delta/, "a governed free model needs no price");
  assert.equal(text(byTestId(view, "overview-count")[0]), "4 of 4 models");
  assert.match(text(byTestId(view, "overview-model-c")[0]), /Not reachable/, "the failing provider's model stays marked");
  await click(view, "overview-model-provider-c");
  assert.equal(app.mocks["/adminPageSection"].takeAdminSection("providers"), "p2");

  await change(view, "overview-filter-provider", "Cloud");
  await change(view, "overview-filter-problems", true);
  assert.deepEqual(rowIds(view, "overview-model-"), ["b"]);
  assert.equal(text(byTestId(view, "overview-count")[0]), "1 of 4 models");
  await click(view, "overview-fix-price-b");
  assert.deepEqual(app.opened, ["providers", "modelCatalog"]);
  assert.equal(app.mocks["/adminPageSection"].takeAdminSection("modelCatalog"), "b");
  act(() => view.unmount());

  const back = await app.open("modelsOverview/BackToOverview.tsx", "BackToOverview", srv, { tab: "modelCatalog" });
  await click(back, "back-to-overview");
  assert.equal(app.opened.at(-1), "modelsOverview");
  const again = await app.open("modelsOverview/AdminModelsOverview.tsx", "AdminModelsOverview", srv);
  assert.equal(byTestId(again, "overview-filter-provider")[0].props.value, "Cloud");
  assert.deepEqual(rowIds(again, "overview-model-"), ["b"]);
  assert.match(byTestId(again, "overview-model-b")[0].props.className, /focused/);
  assert.ok(app.selectors.some((selector) => selector.includes("overview-model-b")));
});

const catalogModel = (id, patch = {}) => ({ id, catalog_key: id, model_id: id, display_name: id, enabled: true, capabilities: {}, cleared_up_to: "level-1",
  provider: { id: "p1", display_name: "Cloud", is_active: true }, approved_data_categories: [], cost: { pricing_input: 1, pricing_output: 2 },
  used_by_workspaces: 0, order_position: null, status: "enabled", issues: [], ...patch });
const CATALOG = { providers: [{ id: "p1", display_name: "Cloud" }], clearance_levels: ["level-1"], models: [
  catalogModel("alpha", { used_by_workspaces: 2, order_position: 1 }), catalogModel("beta", { cost: {} }),
  catalogModel("hidden", { enabled: false, status: "off", cleared_up_to: null })] };

test("catalog: a link to a hidden model shows and opens its row; missing price and clearance are filters with a count", async () => {
  const app = session();
  const srv = server((call) => ok(call.url.includes("model-catalog") ? CATALOG : {}));
  app.mocks["/adminPageSection"].requestAdminSection("modelCatalog", "hidden");
  const view = await app.open("modelCatalog/AdminModelCatalog.tsx", "AdminModelCatalog", srv, {}, ["./ModelCatalogDrawer"]);
  assert.deepEqual(rowIds(view, "catalog-row-"), ["alpha", "beta", "hidden"]);
  assert.equal(stubs(view, "ModelCatalogDrawer")[0].props.row.id, "hidden");
  assert.ok(app.selectors.some((selector) => selector.includes("catalog-row-hidden")));
  assert.equal(byTestId(view, "back-to-overview").length, 0, "nobody came from the overview");
  await change(view, "catalog-filter-status", "price");
  assert.deepEqual(rowIds(view, "catalog-row-"), ["beta"]);
  assert.match(text(byTestId(view, "catalog-count")[0]), /1 of 3 models/);
  await change(view, "catalog-filter-status", "clearance");
  assert.deepEqual(rowIds(view, "catalog-row-"), ["hidden"]);
  await click(view, "catalog-clear-filters");
  assert.equal(rowIds(view, "catalog-row-").length, 3);
});

const provider = (id, name, patch = {}) => ({ id, display_name: name, driver: "litellm_gateway", is_active: true, readiness: { status: "ready" }, ...patch });
const flip = (view, id) => act(async () => { byTestId(view, `provider-enabled-${id}`)[0].props.onClick({ stopPropagation: noop }); });

test("providers: disturbed first with a state filter, a new one is marked, a refused switch says why and can be retried", async () => {
  let refuse = true;
  const srv = server(() => (refuse ? { status: 409, body: { detail: "The gateway is busy" } } : ok({ is_active: false })));
  const { ProvidersList } = load(`${COMPONENTS}/providerTab/ProvidersList.tsx`, { fetch: srv.fetch });
  const providers = [provider("p1", "Cloud"), provider("p2", "Gateway", { readiness: { status: "unavailable" } })];
  const ctx = { providers, expandedProvider: null, handleDeleteProvider: noop, handleToggleProvider: noop };
  const view = await createAsync(createElement(ProvidersList, { ctx }));
  const page = () => text(byTestId(view, "providers-table")[0]);
  assert.ok(page().indexOf("Gateway") < page().indexOf("Cloud"));
  await change(view, "provider-filter-state", "attention");
  assert.doesNotMatch(page(), /Cloud/);
  assert.equal(text(byTestId(view, "provider-count")[0]), "1 of 2 providers");
  await change(view, "provider-filter-state", "");
  await flip(view, "p1");
  await tick();
  assert.match(text(byTestId(view, "provider-toggle-error")[0]), /Cloud could not be disabled: The gateway is busy/);
  assert.equal(byTestId(view, "provider-enabled-p1")[0].props["aria-checked"], true, "the switch still shows the real state");
  refuse = false;
  await click(view, "provider-toggle-retry");
  await tick();
  assert.equal(srv.calls.length, 2);
  assert.equal(byTestId(view, "provider-toggle-error").length, 0);
  assert.equal(byTestId(view, "provider-enabled-p1")[0].props["aria-checked"], false);
  await act(async () => view.update(createElement(ProvidersList, { ctx: { ...ctx, providers: [...providers, provider("p3", "Lab")] } })));
  assert.equal(byTestId(view, "provider-new-p3").length, 1);
  assert.equal(byTestId(view, "provider-new-p1").length, 0);
});

test("providers: switching off names the models, the default and the Workspaces first; Cancel changes nothing", async () => {
  const srv = server((call) => ok(call.method === "PUT" ? { is_active: false } : CATALOG));
  const { ProvidersList } = load(`${COMPONENTS}/providerTab/ProvidersList.tsx`, { fetch: srv.fetch });
  const ctx = { providers: [provider("p1", "Cloud", { active_model_count: 2, model_count: 3 })], expandedProvider: null,
    handleDeleteProvider: noop, handleToggleProvider: noop };
  const view = await createAsync(createElement(ProvidersList, { ctx }));
  const puts = () => srv.calls.filter((call) => call.method === "PUT");
  const press = (label) => act(async () => { view.root.findAll((node) => node.type === "button" && text(node) === label)[0].props.onClick(); });
  await flip(view, "p1");
  await tick();
  includesAll(text(byTestId(view, "provider-switch-off-impact")[0]), ["alpha", "platform default", "2 Workspaces", "beta"]);
  assert.doesNotMatch(text(byTestId(view, "provider-switch-off-impact")[0]), /hidden/);
  await press("Cancel");
  assert.equal(puts().length, 0);
  assert.equal(byTestId(view, "provider-switch-off-impact").length, 0);
  await flip(view, "p1");
  await tick();
  await press("Switch off");
  await tick();
  assert.deepEqual(puts().map((call) => call.body), [{ is_active: false }]);
});

const orderModel = (key, patch = {}) => ({ catalog_key: key, display_name: key.toUpperCase(), provider: "Cloud", enabled: true, cleared_up_to: "level-1", capabilities: {}, ...patch });

test("defaults: old and new default are compared before saving, and the saved message survives the new order", async () => {
  const models = [orderModel("a"), orderModel("b", { provider_active: false }), orderModel("c")];
  const pageOf = (order) => ({ order, fallback: "next", tasks: [], models });
  const { AdminDefaultAndFallback } = loadStubbed(`${COMPONENTS}/modelSelection/AdminDefaultAndFallback.tsx`,
    ["/SegmentedTabs", "/EngineCards", "/LocalModelsCard", "./ExplainTurn", "./SeatGenerationCard"], {}, { "./modelSelectionApi": {
      loadSelection: async () => pageOf([models[0], models[1]]), saveOrder: async (keys) => pageOf(keys.map((key) => models.find((item) => item.catalog_key === key))) } });
  const view = await createAsync(createElement(AdminDefaultAndFallback));
  assert.equal(byTestId(view, "order-changes").length, 0);
  assert.match(text(byTestId(view, "order-row-b")[0]), /provider is switched off/);
  await change(view, "order-add-select", "c");
  await click(view, "order-add");
  await act(async () => view.root.findAll((node) => node.props["aria-label"] === "Remove A from the order")[0].props.onClick());
  await act(async () => view.root.findAll((node) => node.props["aria-label"] === "Move C up")[0].props.onClick());
  assert.match(text(byTestId(view, "order-changes")[0]), /Platform default: A → C/);
  await click(view, "order-save");
  assert.match(text(view.root), /Saved: platform order and fallback/);
  assert.match(text(byTestId(view, "platform-order")[0]), /^1C/);
  assert.equal(byTestId(view, "order-changes").length, 0);
});

test("budgets: sorted by use, near and at the limit marked, missing prices named, a changed limit shows the stored one", async () => {
  const budget = (id, used, patch = {}) => ({ id, scope_label: id, period: "monthly", amount_usd: "100", used_usd: used, warn_at_percent: 80, block_at_percent: 100, ...patch });
  const srv = server((call) => {
    if (call.url.endsWith("/runtime-settings")) return ok({ runtime_request_timeout_seconds: 60 });
    if (call.url.endsWith("/limits/overview")) return ok({ budgets: [budget("low", "10"), budget("off", "99", { is_active: false }), budget("near", "85"), budget("full", "100")] });
    return ok(call.url.endsWith("/model-catalog/overview") ? OVERVIEW : {});
  });
  const view = await render(`${COMPONENTS}/limits/AdminLimitsAndBudgets.tsx`, "AdminLimitsAndBudgets", srv);
  await tick();
  assert.match(text(byTestId(view, "budget-table")[0]), /full.*At the limit.*near.*Near the limit.*low.*off \(off\)/);
  assert.match(text(byTestId(view, "limits-missing-prices")[0]), /1 model has no price.*Beta/);
  assert.equal(byTestId(view, "limit-stored-runtime_request_timeout_seconds").length, 0);
  await change(view, "limit-runtime_request_timeout_seconds", "90");
  assert.match(text(byTestId(view, "limit-stored-runtime_request_timeout_seconds")[0]), /60/);
});

test("policies: source and change filters with a count, and a locked New policy leads to the review", async () => {
  const item = (id, source, state) => ({ id, name: id, source, change: state, sentence: [], references: {} });
  const view = readPolicyView({ version: { version: 3, state: "draft" }, published_version: 2,
    items: [item("one", "builder", "unchanged"), item("two", "builder", "changed"), item("three", "hand_written", "new")] });
  const { PolicyList } = loadStubbed(`${COMPONENTS}/policyEngine/PolicyList.tsx`, ["/AdminHeaderSlot"], { Intl });
  const entities = { workspaces: [], namedConnections: [], connectorFamilies: [] };
  const page = await createAsync(createElement(PolicyList, { view, filters: NO_FILTERS, onFilters: noop, entities, groups: [], loadingGenerated: false,
    onOpen: noop, menuFor: () => [], onNew: noop, onTemplates: null, empty: "none" }));
  assert.equal(text(byTestId(page, "policy-count")[0]), "3 of 3 policies");
  await change(page, "policy-filter-change", "changed");
  assert.match(text(byTestId(page, "policy-row")[0]), /two.*Draft · changed/);
  assert.equal(text(byTestId(page, "policy-count")[0]), "1 of 3 policies");
  await change(page, "policy-filter-source", "hand_written");
  assert.equal(byTestId(page, "policy-empty-filtered").length, 1);
  await click(page, "policy-clear-filters");
  assert.equal(byTestId(page, "policy-row").length, 3);
  let reviewed = 0;
  const lock = await render(`${COMPONENTS}/policyEngine/PolicyListScope.tsx`, "PolicyReviewLock", server(() => ok({})), { onOpenReview: () => { reviewed += 1; } });
  await click(lock, "policy-open-review");
  assert.equal(reviewed, 1);
});

test("approval rule: old and new rule before saving; a reader sees the current rule", async () => {
  const options = [{ value: "four_eyes", label: "Four-eyes" }, { value: "single_admin", label: "Single admin" }];
  const srv = server(() => ok({ rule: "four_eyes", label: "Four-eyes", options, self_approval_source: "dev_flag" }));
  const view = await render(`${COMPONENTS}/approvalRule/AdminApprovalRule.tsx`, "AdminApprovalRule", srv, { isAdmin: true });
  await act(async () => byTestId(view, "approval-rule-single_admin")[0].props.onChange());
  assert.match(text(byTestId(view, "approval-rule-changes")[0]), /Four-eyes → Single admin/);
  assert.match(text(byTestId(view, "approval-rule-dev-flag")[0]), /platform operator/);
  const reader = await render(`${COMPONENTS}/approvalRule/AdminApprovalRule.tsx`, "AdminApprovalRule", srv, { isAdmin: false });
  assert.match(text(byTestId(reader, "approval-rule-current")[0]), /Current rule: Four-eyes/);
});

test("tool approvals: additions first, the effective rule before saving, and a refused tool name marks its field", async () => {
  const own = (tools = []) => ({ require_for_risks: [], require_for_tools: tools, exempt_tools: [] });
  const payload = { default: { ...own(["send_email"]), require_for_risks: ["admin"] }, risks: ["admin"], tools: [{ name: "web_search", risk: "read" }],
    workspaces: [{ id: "w1", name: "Harbor", mode: "inherit", own: own() }, { id: "w2", name: "Dock", mode: "add", own: own(["web_search"]) }], mcp: {} };
  const srv = server((call) => (call.method === "PUT" ? { status: 422, body: { detail: { code: "tool_approval_tool_invalid", message: "x" } } } : ok(payload)));
  const view = await render(`${COMPONENTS}/toolApprovals/ToolApprovalsPage.tsx`, "ToolApprovalsPage", srv);
  const table = () => text(byTestId(view, "approval-workspaces")[0]);
  assert.match(table(), /Dock.*Inherited: Admin risk, plus 1 tool.*Harbor/);
  await change(view, "approval-filter", "add");
  assert.doesNotMatch(table(), /Harbor/);
  assert.equal(text(byTestId(view, "approval-count")[0]), "1 of 2 Workspaces");
  await click(view, "approval-edit-w2");
  assert.match(text(byTestId(view, "approval-effective")[0]), /Admin.*Send email.*Web search/);
  await act(async () => { view.root.findAll((node) => node.props.type === "radio" && node.props.value === "inherit")[0].props.onChange(); });
  assert.doesNotMatch(text(byTestId(view, "approval-effective")[0]), /Always ask(?:(?!Never ask).)*Web search/);
  assert.match(text(byTestId(view, "approval-removes-own")[0]), /Web search/);
  await act(async () => { view.root.findAll((node) => node.type === "button" && text(node) === "Cancel")[0].props.onClick(); });
  await click(view, "approval-edit-default");
  await click(view, "approval-save");
  await tick();
  assert.equal(byTestId(view, "approval-drawer").length, 1, "the dialog stays open");
  assert.equal(byTestId(view, "approval-unattended-input")[0].props["aria-invalid"], true);
});

test("command safety: changed values before saving, a problem names its field, locked rules say so, overrides first", async () => {
  const body = { checks: [{ key: "llm_risk", label: "AI risk review", description: "d", outcomes: ["ask"], enabled: true }],
    llm_risk: { timeout_seconds: 8, review_threshold: 40, deny_threshold: 80 }, lists: { commands: ["ls"] },
    guard_rules: [{ id: "g1", label: "Guard", enabled: true, locked: true }], custom_guard_rules: [],
    workspaces: [{ id: "w1", name: "Harbor", mode: "inherit", differences: ["stale"] }, { id: "w2", name: "Dock", mode: "override", differences: ["Timeout 20"] }] };
  const srv = server(() => ok(body));
  const view = await render(`${COMPONENTS}/commandSafety/CommandSafetyPage.tsx`, "CommandSafetyPage", srv);
  assert.equal(byTestId(view, "command-guard-g1")[0].props["aria-disabled"], true);
  assert.match(text(view.root), /Locked by the platform/);
  assert.match(text(byTestId(view, "command-workspaces")[0]), /Dock.*Timeout 20.*Harbor/);
  assert.doesNotMatch(text(byTestId(view, "command-workspaces")[0]), /stale/);
  await change(view, "command-override-filter", "override");
  assert.doesNotMatch(text(byTestId(view, "command-workspaces")[0]), /Harbor/);
  await change(view, "command-timeout_seconds", "20");
  assert.match(text(byTestId(view, "command-changes")[0]), /Timeout \(seconds\): 8 → 20/);
  await change(view, "command-deny_threshold", "10");
  assert.equal(byTestId(view, "command-save")[0].props.disabled, true);
  assert.equal(byTestId(view, "command-deny_threshold")[0].props["aria-invalid"], true);
  const focused = [];
  const form = { querySelector: (selector) => ({ focus: () => focused.push(selector) }) };
  await act(async () => { byTestId(view, "gate-problem")[0].props.onClick({ currentTarget: { closest: () => form } }); });
  assert.ok(focused[0].includes("command-deny_threshold"));
});

test("content security: gaps can be filtered and reviewed, shadow mode warns, every cell has text", async () => {
  const cell = (category, tone, label) => ({ category, outcome: tone, text: label, tone });
  const coverage = { mode: "shadow", categories: [{ id: "pii", label: "x" }], detectors: 1, content_policies: 1, rows: [
    { key: "prompt", label: "User prompt", sub: "", cells: [cell("pii", "refuse", "")] },
    { key: "ingest", label: "Uploads", sub: "", cells: [cell("pii", "none", "Not scanned")] }] };
  const srv = server(() => ok({ coverage, approved_models: [], levels: [] }));
  const view = await render(`${COMPONENTS}/contentSecurity/ContentSecurityPage.tsx`, "ContentSecurityPage", srv);
  assert.match(text(byTestId(view, "content-mode-warning")[0]), /not enforced.*Open Policies/);
  assert.match(text(byTestId(view, "content-coverage")[0]), /User prompt.*Not reported/);
  await change(view, "content-gap-filter", "gaps");
  assert.doesNotMatch(text(byTestId(view, "content-coverage")[0]), /User prompt/);
  await click(view, "content-review-gaps");
  includesAll(text(byTestId(view, "content-gaps")[0]), ["Uploads", "Personal data", "Detector", "Policy", "Effect"]);
});

test("classification: a changed cell shows the published value, and Changed filters the rows", async () => {
  const rules = { seat_allowed: true, device_runs_allowed: true };
  const props = { levels: [{ key: "team", label: "Team", description: "", color: null }], rows: matrixRows([]), onCell: noop,
    published: [{ level: "team", rules }], rules: [{ level: "team", rules: { ...rules, seat_allowed: false } }] };
  const view = await render(`${COMPONENTS}/dataClassification/ClassificationMatrix.tsx`, "ClassificationMatrix", server(() => ok({})), props);
  assert.equal(text(byTestId(view, "matrix-cell-seat-team")[0]), "Off");
  assert.match(text(byTestId(view, "matrix-row-seat")[0]), /was Allowed/);
  await change(view, "matrix-changed-only", true);
  assert.deepEqual(rowIds(view, "matrix-row-"), ["seat"]);
  const calm = await render(`${COMPONENTS}/dataClassification/ClassificationMatrix.tsx`, "ClassificationMatrix", server(() => ok({})), { ...props, rules: props.published });
  assert.equal(byTestId(calm, "matrix-changed-only").length, 0);
  assert.deepEqual(plain(rowIds(calm, "matrix-row-")).length, matrixRows([]).length);
});
