// Run: node --import ./tests/unit/register-ts.mjs --test tests/unit/agentsWorkflowsGerman.test.mjs
//
// Agents, Skills, Tools, Schedules and Actions in German: labels, filters, empty states and the next step follow the
// language; names and other data stay as they are.
import { ADMIN, act, assert, browser, byId, click, h, labelled, loadModule, show, test, text } from "./phase20agentsSupport.mjs";
import { presentWorkerApplication } from "../../src/admin/components/scheduler/workerApplicationModel.ts";

const noop = () => {};

/** Renders a component in German, with one i18n instance for the whole page. */
async function german(file, name, props, stubs = {}) {
  const i18n = loadModule("i18n/index.ts");
  const Component = loadModule(`${ADMIN}${file}`, { globals: browser().globals, stubs: { "/i18n/index": i18n, ...stubs } })[name];
  const view = await show(Component, props);
  await act(async () => { i18n.setLocale("de"); });
  return view;
}

const buttons = (view) => view.root.findAll((node) => node.type === "button").map((node) => text(node).trim());
const headers = (view) => view.root.findAll((node) => node.type === "th").map((node) => text(node).trim());

test("agents: search, filter, column heads and New agent are German; agent names are data", async () => {
  const view = await german("agentsTab/AgentsOverviewPage.tsx", "AgentsOverviewPage", { ctx: {
    projects: [], handleOpenAgentForm: noop, setSelectedAgentPanelId: noop,
    panelAgents: [{ id: "a-1", name: "Writer", description: "Writes", capabilityCeiling: "change", isActive: true }],
  } });
  assert.ok(labelled(view.root, "Agenten durchsuchen"));
  assert.ok(buttons(view).includes("Neuer Agent"));
  assert.deepEqual(headers(view).slice(0, 4), ["Agent", "Fähigkeitsgrenze", "Standard-Workflow", "Geltungsbereich"]);
  assert.match(text(view.root), /Writer/);
  assert.doesNotMatch(text(view.root), /New agent|Any capability|Agents are shared/);
});

test("skills: the category column folds behind a button that names the chosen category", async () => {
  const chosen = [];
  const view = await german("skillCatalog/SkillCatalogTree.tsx", "SkillCatalogTree", {
    rows: [], category: "", tag: "", onCategory: (key) => chosen.push(key), onTag: noop,
    categories: [{ key: "review", label: "Review", archived: false, children: [] }],
  });
  const toggle = () => byId(view.root, "skills-tree-toggle")[0];
  assert.equal(toggle().props["aria-expanded"], false);
  assert.equal(toggle().props["aria-controls"], byId(view.root, "skills-tree")[0].props.id);
  await click(toggle());
  assert.equal(toggle().props["aria-expanded"], true);
  await click(byId(view.root, "skills-tree-review")[0]);
  assert.deepEqual(chosen, ["review"]);
});

test("tools: search, both filters and the column heads are German; tool names are data", async () => {
  const tools = [{ name: "knowledge_search", description: "", is_core: true, source: "platform" }];
  const view = await german("AdminToolCatalogTab.tsx", "AdminToolCatalogTab", {
    ctx: { toolCatalog: tools, filteredToolCatalog: tools, connectorCatalogSearch: "", setConnectorCatalogSearch: noop },
  }, { "/AdminDefaultToolSetsSection": { AdminDefaultToolSetsSection: () => h("i") }, "/AreaPurpose": { AreaPurpose: () => h("i") } });
  assert.ok(labelled(view.root, "Werkzeuge durchsuchen"));
  assert.deepEqual(headers(view), ["Werkzeug", "Verfügbarkeit", "Quelle"]);
  assert.match(text(view.root), /Alle Quellen.*Jede Verfügbarkeit.*knowledge_search/s);
  assert.doesNotMatch(text(view.root), /All sources|Any availability/);
});

test("schedules: without actions, the empty state, its link and the disabled button are German", async () => {
  const view = await german("AdminSchedulersTab.tsx", "AdminSchedulersTab", { ctx: {
    schedulers: [], setSchedulers: noop, tasks: [], showSchedulerForm: false, schedulerFormCron: "", onCreateScheduler: noop,
    onOpenSchedulerForm: noop, onToggleScheduler: noop, onDeleteScheduler: noop,
  } });
  const create = byId(view.root, "scheduler-new")[0];
  assert.deepEqual([text(create), create.props.disabled], ["Neuer Zeitplan", true]);
  assert.match(text(byId(view.root, "scheduler-needs-action")[0]), /^Noch keine Aktionen; ein Zeitplan braucht eine/);
  assert.ok(buttons(view).includes("Aktionen öffnen"));
});

test("schedules: the worker status has German words and keeps the worker's zone; English is the default", () => {
  const now = new Date("2026-10-04T12:00:00Z");
  const applied = { status: "applied", next_run_at: "2026-10-05T07:00:00Z", timezone: "Europe/Zurich" };
  const view = presentWorkerApplication(applied, now, "de");
  assert.deepEqual([view.tone, view.label], ["applied", "Vom Worker übernommen"]);
  assert.match(view.nextRun, /09:00 \(Europe\/Zurich\)$/);
  assert.match(presentWorkerApplication({ ...applied, timezone: "Not/AZone" }, now, "de").nextRun, /07:00 \(UTC\)$/);
  assert.equal(presentWorkerApplication(applied, now).label, "Applied by the worker");
});

test("actions: the summary and the empty state are German and New action is offered once", async () => {
  const view = await german("AdminTasksTab.tsx", "AdminTasksTab", { ctx: { tasks: [], expandedTask: null, taskRuns: {}, onOpenTaskForm: noop } },
    { "/AdminTaskForm": { AdminTaskForm: () => null } });
  assert.equal(text(byId(view.root, "actions-summary")[0]), "0 aktiv · 0 laufend · 0 in der Warteschlange");
  assert.equal(text(byId(view.root, "actions-empty")[0]), "Noch keine Aktionen.");
  assert.deepEqual(buttons(view), ["Neue Aktion"]);
});
