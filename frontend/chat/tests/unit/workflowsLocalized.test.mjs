// Run: node --import ./tests/unit/register-ts.mjs --test tests/unit/workflowsLocalized.test.mjs
//
// Workflows in English and German: an open page follows the language, the quick views by state, a switch that failed
// says why in its own row, and a check result never blames the workflow for a list that could not be loaded.
import { readFileSync } from "node:fs";

import {
  ADMIN, FLOWS, RESULTS, act, assert, browser, byId, click, h, labelled, loadModule, show, test, text, tick,
} from "./phase20agentsSupport.mjs";
import { stateCounts, NO_CHECK_FILTER } from "../../src/admin/components/agentsWorkflows/workflows/checkResultsModel.ts";
import { ageLabel, activeFilterLabels } from "../../src/admin/components/agentsWorkflows/workflows/workflowListModel.ts";
import { workflowProblemText } from "../../src/admin/components/agentsWorkflows/workflows/workflowProblems.ts";
import { failedCheckLabel, readCheckResults } from "../../src/admin/components/agentsWorkflows/workflows/workflowsModel.ts";

const DIR = `${ADMIN}agentsWorkflows/workflows/`;

// One i18n instance for the page and the test, so the test changes the language of the rendered page.
function localizedPage(file, name) {
  const i18n = loadModule("i18n/index.ts");
  const stubs = {
    "/i18n/index": i18n,
    "/PhasedWorkflowEditor": { PhasedWorkflowEditor: () => h("div", { "data-testid": "editor" }) },
  };
  const Page = loadModule(`${DIR}${file}`, { globals: browser().globals, stubs })[name];
  const speak = async (locale) => { await act(async () => { i18n.setLocale(locale); }); };
  return { Page, speak };
}

const refusal = (status, message, code = null) => Object.assign(new Error(message), { status, code });
const toggle = (view, key) => byId(view.root, `workflow-active-${key}`)[0];
const rowKeys = (view) => view.root.findAll((node) => node.type === "tr" && /^workflow-row-/.test(node.props["data-testid"] ?? ""))
  .map((node) => node.props["data-testid"].slice("workflow-row-".length));
const flip = async (view, key, checked) => {
  await act(async () => { toggle(view, key).props.onChange({ target: { checked } }); });
  await tick();
};

test("an open Workflows list follows the language; names and keys stay as they are", async () => {
  const { Page, speak } = localizedPage("WorkflowsPage.tsx", "WorkflowsPage");
  const view = await show(Page, { view: "list", readJson: async () => FLOWS });
  assert.match(text(view.root), /New workflow/);
  await speak("de");
  const german = text(view.root);
  assert.match(german, /Neuer Workflow/);
  assert.match(german, /Veröffentlicht/);
  assert.match(german, /laufende Läufe gehen weiter/);
  assert.match(german, /Bug fix.*bug-fix/s);
  assert.doesNotMatch(german, /New workflow|Published|Last changed|Check results/);
  assert.ok(labelled(view.root, "Workflows durchsuchen"));
  assert.deepEqual(byId(view.root, "workflow-row-bug-fix")[0].findAllByType("td").map((cell) => cell.props["data-l"]),
    ["Workflow", "Status", "Ein", "Zuletzt geändert", "Von", "Läufe (30 T.)"]);
  await speak("en");
  assert.match(text(view.root), /Published/);
});

test("the quick views split on and off; a workflow just switched stays in view until another view is chosen", async () => {
  const { Page } = localizedPage("WorkflowsPage.tsx", "WorkflowsPage");
  const posts = [];
  const readJson = async (url, init) => { if (init?.method === "POST") posts.push([url, JSON.parse(init.body)]); return FLOWS; };
  const view = await show(Page, { view: "list", readJson });
  await click(byId(view.root, "workflows-activity-off")[0]);
  assert.deepEqual(rowKeys(view), ["old-one"]);
  await flip(view, "old-one", true);
  assert.deepEqual(posts, [["/api/v1/flows/f0/active", { active: true }]]);
  assert.equal(toggle(view, "old-one").props.checked, true);
  assert.deepEqual(rowKeys(view), ["old-one"]);
  assert.equal(text(byId(view.root, "workflows-activity-off")[0]), "Off0", "the count is the saved state");
  await click(byId(view.root, "workflows-activity-on")[0]);
  assert.deepEqual(rowKeys(view), ["bug-fix", "old-one"]);
  await click(byId(view.root, "workflows-activity-off")[0]);
  assert.deepEqual(rowKeys(view), []);
  assert.match(text(view.root), /No workflow matches these filters/);
});

test("a switch in progress ignores a second change; a refusal leaves it as it was and says why in its row", async () => {
  const { Page, speak } = localizedPage("WorkflowsPage.tsx", "WorkflowsPage");
  let refuse;
  let posts = 0;
  const readJson = async (_url, init) => {
    if (init?.method !== "POST") return FLOWS;
    posts += 1;
    return new Promise((_resolve, reject) => { refuse = () => reject(refusal(403, "Forbidden")); });
  };
  const view = await show(Page, { view: "list", readJson });
  await flip(view, "bug-fix", false);
  assert.equal(toggle(view, "bug-fix").props["aria-disabled"], true);
  assert.equal(toggle(view, "old-one").props["aria-disabled"], false);
  await flip(view, "bug-fix", false);
  assert.equal(posts, 1);
  await act(async () => { refuse(); });
  await tick();
  assert.equal(toggle(view, "bug-fix").props.checked, true);
  assert.equal(toggle(view, "bug-fix").props["aria-disabled"], false);
  assert.equal(text(byId(view.root, "workflow-problem-bug-fix")[0]),
    "Bug fix could not be switched off. Your account has no permission for this. Ask a platform admin.");
  assert.equal(byId(view.root, "workflow-problem-old-one").length, 0);
  await speak("de");
  assert.match(text(byId(view.root, "workflow-problem-bug-fix")[0]), /^Bug fix konnte nicht ausgeschaltet werden\. Ihr Konto hat/);
});

test("a problem says what failed and why; a server's own message is quoted, not translated", () => {
  const load = (error, locale = "en") => workflowProblemText(locale, { action: "load", error });
  assert.equal(load(new Error("List refused")), "The workflows could not be loaded. List refused");
  assert.equal(load(new Error("List refused"), "de"),
    "Die Workflows konnten nicht geladen werden. Meldung des Servers: List refused");
  assert.match(load(refusal(503, "Service Unavailable")), /busy or restarting/);
  assert.match(load(refusal(0, "x", "timeout")), /did not answer in time/);
  assert.match(load(new TypeError("Failed to fetch")), /cannot be reached/);
  assert.match(load(null), /Try again\.$/);
  const archived = { action: "switchOn", name: "Old one", error: refusal(409, "x", "flow_archived") };
  assert.equal(workflowProblemText("en", archived), "Old one could not be switched on. An archived workflow cannot be switched on or off.");
});

test("check results in German: the result views, the outcome words and the reason; keys stay as they are", async () => {
  const { Page, speak } = localizedPage("CheckResultsTable.tsx", "CheckResultsTable");
  const readJson = async (url) => {
    if (url.includes("/workflow-checks/")) return RESULTS;
    throw refusal(503, "Service Unavailable");
  };
  const view = await show(Page, { readJson });
  await speak("de");
  assert.equal(text(byId(view.root, "check-state-stop_blocked")[0]), "Stop blockiert2");
  assert.match(text(byId(view.root, "check-row-r1")[0]), /bug-fix.*Bestanden.*Prüfungen ansehen/s);
  await click(byId(view.root, "check-row-r2")[0], { currentTarget: { querySelector: () => null } });
  const panel = text(byId(view.root, "check-result-panel")[0]);
  assert.match(panel, /Evidence retrieved.*Fehlgeschlagen.*Ein Werkzeug wurde aufgerufen · blockierend.*No search was run\./s);
  assert.match(panel, /Workflow-Liste ist gerade nicht verfügbar/);
  assert.doesNotMatch(panel, /entfernt, umbenannt/, "a missing list says nothing about the workflow");
});

test("pure words: ages, filters, the reason of a check without a description and the order of the result views", () => {
  const now = Date.parse("2026-11-09T12:00:00Z");
  assert.deepEqual(["2026-11-09T09:00:00Z", "2026-11-08T12:00:00Z", "2026-10-15T12:00:00Z", "2026-06-01T12:00:00Z", null]
    .map((value) => ageLabel(value, now, "de")), ["vor 3 Std.", "vor 1 Tag", "vor 25 Tagen", "vor 5 Monaten", "—"]);
  assert.deepEqual(activeFilterLabels({ query: "bug", capability: "change", scope: "global", activity: "off" }, "de"),
    ["Suche „bug“", "Aus", "Ändern", "Nur global"]);
  const [row] = readCheckResults({ results: [{ id: "r", results: [{ type: "tool_called", outcome: "failed", blocking: true }] }] });
  assert.equal(failedCheckLabel(row), "A tool was called", "never the raw type code");
  assert.deepEqual(stateCounts(readCheckResults(RESULTS), { ...NO_CHECK_FILTER, runtime: "replay" }),
    [{ state: "stop_blocked", count: 1 }, { state: "passed", count: 0 }]);
});

test("the page's styles use the touch size on a phone and no fixed colours", () => {
  const css = readFileSync(new URL(`../../src/${DIR}workflowsPage.css`, import.meta.url), "utf8");
  const phone = css.slice(css.indexOf("@media (max-width: 760px)"));
  assert.match(phone, /\.workflows-view \.aw-switch \{ min-height: var\(--ds-control-touch\); \}/);
  assert.doesNotMatch(css, /#[0-9a-f]{3,8}\b|rgba?\(/i);
});
