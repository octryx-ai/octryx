// The bundled shortcuts and the host's route list against the pages the app really opens.
import assert from "node:assert/strict";
import { existsSync, readdirSync, readFileSync } from "node:fs";
import { test } from "node:test";
import { AGENTS_AREA_ENTRIES } from "../../src/chat/agents/agentsAreaMenu.ts";
import { CODING_NAV_ITEMS, codingDestination, codingViewParam } from "../../src/chat/coding/codingNav.ts";
import { readPersonalTab } from "../../src/chat/devices/personalSettingsTab.ts";
import { visibleToReader } from "../../src/chat/work/workAccess.ts";
import { entryViewParam, WORK_AREA_ENTRIES } from "../../src/chat/work/workAreaMenu.ts";
import { workLocation, workViewOf } from "../../src/chat/work/workNavRedirects.ts";
import { adminPanelArea, areaForRole } from "../../src/chat/workspaceDestinations.ts";
import { readUrlAgentsView } from "../../src/features/agents/agentsFocus.ts";
import { createPageFinder } from "../../src/features/extensions/pageFinderRegistry.ts";
import { findPageRoute, isPageOffered, PAGE_ROUTES } from "../../src/features/extensions/pageFinderRoutes.ts";
import { isAdminAreaKey, resolveAdminAreaTab } from "../../src/features/navigation/adminPanelAreas.ts";

const root = new URL("../../src/modules/", import.meta.url);
const files = readdirSync(root).sort()
  .map((name) => new URL(`${name}/navigation.contribution.ts`, root)).filter((file) => existsSync(file));
const contributions = (await Promise.all(files.map((file) => import(file.href)))).map((module) => module.contribution);
const pages = contributions.flatMap((contribution) => contribution.pages);
const finder = createPageFinder(contributions);

const member = { isAdmin: false, canReadWork: true, canManageWork: false, workspaceId: "w1", connectors: ["jira"] };
const manager = { ...member, canManageWork: true };
const workspaceAdmin = { ...member, workspaceAdmin: "active" };
const admin = { ...manager, isAdmin: true };
const search = (access, query, locale = "en") => finder.find({ ...access, query, locale });
// Every label has a vowel, so these queries together list all pages a person is offered.
const offered = (access) => new Set([..."aeiou"].flatMap((query) => search(access, query)).map((match) => match.id));
const under = (found, prefix) => [...found].filter((id) => id.startsWith(prefix)).sort();

test("every bundled shortcut is accepted and has its own label in each language", () => {
  assert.ok(files.length > 0);
  assert.deepEqual(finder.rejected, []);
  assert.deepEqual([...offered(admin)].sort(), pages.map((page) => page.id).sort());
  for (const locale of ["en", "de"]) {
    const labels = pages.map((page) => page.label[locale].toLowerCase());
    assert.deepEqual(labels.filter((label, index) => labels.indexOf(label) !== index), [], locale);
  }
});

test("the host discovers whole modules", () => {
  const host = readFileSync(new URL("../features/extensions/UiModules.tsx", root), "utf8");
  assert.match(host, /import\.meta\.glob<[^>]*>\("\.\.\/\.\.\/modules\/\*\/navigation\.contribution\.ts", \{ eager: true \}\)/);
  assert.match(host, /<PageFinderContext\.Provider value=\{pageFinder\}>\{children\}/);
});

test("every route opens its own page and not a fallback", () => {
  for (const { area, params } of PAGE_ROUTES) {
    const query = `?${new URLSearchParams({ area, ...params })}`;
    if (area === "work") assert.equal(workViewOf(workLocation(query)), params.work_view);
    else if (area === "coding") assert.equal(codingViewParam(codingDestination(query, true)), params.coding_view);
    else if (area === "agents" && params.agents_view) assert.equal(readUrlAgentsView(query), params.agents_view);
    else if (area === "personal") assert.equal(readPersonalTab(query), params.tab);
    else if (isAdminAreaKey(area)) assert.equal(resolveAdminAreaTab(area, params.tab, true), params.tab);
    else assert.deepEqual(params, {}, area);
  }
});

test("a member or Workspace admin is never offered a page the app would replace", () => {
  const panelRoutes = PAGE_ROUTES.filter((entry) => isAdminAreaKey(entry.area) && entry.params.tab);
  for (const route of panelRoutes.filter((entry) => isPageOffered(entry, workspaceAdmin))) {
    assert.equal(areaForRole(route.area, false, route.params.tab), route.area);
    assert.equal(adminPanelArea(route.area, route.params.tab, false), route.area);
    assert.equal(resolveAdminAreaTab(route.area, route.params.tab, false), route.params.tab);
  }
});

test("the Work, Coding and Agents menus and the route list agree", () => {
  for (const entry of WORK_AREA_ENTRIES) {
    const view = entryViewParam(entry);
    const route = findPageRoute(entry.host, { [view.name]: view.value });
    assert.ok(route, view.value);
    assert.equal(isPageOffered(route, member), visibleToReader(entry.host, entry.key), view.value);
    assert.ok(isPageOffered(route, manager), view.value);
  }
  for (const { key } of CODING_NAV_ITEMS) {
    const route = findPageRoute("coding", { coding_view: codingViewParam(key) });
    assert.equal(isPageOffered(route, member), visibleToReader("coding", key), key);
  }
  for (const entry of AGENTS_AREA_ENTRIES) {
    const route = findPageRoute("agents", entry.host === "agents" ? { agents_view: entry.key } : { tab: entry.tab });
    assert.ok(route, entry.label);
    assert.equal(isPageOffered(route, member), entry.host === "agents", entry.label);
  }
});

test("each role is offered only its pages", () => {
  const forMember = offered(member);
  assert.deepEqual(under(forMember, "work."),
    ["work.board", "work.epics", "work.flows", "work.plans", "work.reviews", "work.runs", "work.table"]);
  assert.deepEqual(under(forMember, "coding."), ["coding.map", "coding.repositories"]);
  assert.deepEqual(under(forMember, "knowledge."),
    ["knowledge.documents", "knowledge.explore", "knowledge.research", "knowledge.search"]);
  assert.deepEqual(under(forMember, "agents."), ["agents.classification", "agents.clients", "agents.install", "agents.policy"]);
  assert.deepEqual(under(forMember, "operations."), ["operations.live"]);
  assert.deepEqual(under(forMember, "admin."), []);

  const forManager = offered(manager);
  assert.deepEqual([...forManager].filter((id) => !forMember.has(id)).sort(),
    ["coding.pipeline", "coding.rules", "coding.sessions", "work.intake", "work.writeback"]);
  assert.deepEqual(under(offered({ ...manager, canReadWork: false }), "work."), []);
});

test("the write-back page is found only while its connector is known to be installed", () => {
  const all = offered(admin);
  for (const connectors of [undefined, null, [], ["servicenow"], "jira"]) {
    const found = offered({ ...admin, connectors });
    assert.deepEqual([...all].filter((id) => !found.has(id)), ["work.writeback"], String(connectors));
  }
});

test("Workspace admins find exactly the extra pages their right opens", () => {
  const forMember = offered(member);
  const extra = (access) => [...offered({ ...member, ...access })].filter((id) => !forMember.has(id)).sort();
  assert.deepEqual(extra({ workspaceAdmin: "active" }), ["knowledge.sources", "operations.compliance", "operations.costs"]);
  assert.deepEqual(extra({ workspaceAdmin: "any" }), ["operations.compliance"]);
  for (const right of ["none", undefined, null, true, "true", "admin", "ACTIVE", ["active"]]) {
    assert.deepEqual(extra({ workspaceAdmin: right }), [], String(right));
  }
});

test("a Workspace admin right without a workspace opens no workspace page", () => {
  const without = (right) => [...offered({ ...member, workspaceId: null, workspaceAdmin: right })];
  const base = without(undefined).sort();
  assert.deepEqual(without("active").sort(), base, "an active right that names no workspace is ambiguous");
  assert.deepEqual(without("any").sort(), [...base, "operations.compliance"].sort());
});

test("pages of a workspace are not offered without one", () => {
  const global = ["agents.install", "chat.conversations", "help.setup", "personal.devices", "personal.notifications",
    "personal.profile"];
  assert.deepEqual([...offered({ ...manager, workspaceId: null })].sort(), global);
  const forAdmin = offered({ ...admin, workspaceId: null });
  assert.deepEqual(under(forAdmin, "work."), []);
  assert.deepEqual(under(forAdmin, "coding."), ["coding.engineering"]);
  assert.deepEqual(under(forAdmin, "knowledge."), []);
  assert.ok(forAdmin.has("admin.researchProfiles"));
  assert.ok(forAdmin.has("operations.live"), "a platform admin sees all workspaces there");
  assert.ok(forAdmin.has("admin.users"));
});

test("tasks are found in either language and shown in the chosen one", () => {
  assert.equal(search(member, "tickets")[0].id, "work.board");
  assert.deepEqual(search(member, "Pläne", "de").map((match) => match.label), ["Pläne", "Pläne zur Prüfung"]);
  assert.deepEqual(search(manager, "pipeline").map((match) => match.id), ["coding.pipeline"]);
  assert.deepEqual(search(member, "hochladen"), [
    { id: "knowledge.documents", label: "Documents", area: "knowledge", params: { tab: "knowledgeSources" } },
  ]);
  assert.deepEqual(search(member, "pipeline"), []);
});

test("moved platform pages are searchable by their previous names in both languages", () => {
  for (const [id, en, de] of [
    ["operations.problems", "Problems", "Probleme"],
    ["operations.restApiCalls", "REST API calls", "REST-API-Aufrufe"],
    ["workflows.schedules", "Schedules", "Zeitpläne"],
    ["workflows.actions", "Scheduled actions", "Geplante Aktionen"],
    ["admin.researchProfiles", "Research profiles", "Rechercheprofile"],
    ["coding.engineering", "Engineering knowledge", "Engineering-Wissen"],
  ]) {
    for (const [query, locale] of [[en, "de"], [de, "en"]]) {
      const match = search(admin, query, locale).find((page) => page.id === id);
      assert.equal(match?.label, pages.find((page) => page.id === id).label[locale], query);
      assert.equal(search(workspaceAdmin, query, locale).some((page) => page.id === id), false, query);
    }
  }
});

test("the engineering page stays out of both non-admin paths", () => {
  for (const query of ["?area=coding&coding_view=knowledge", "?area=knowledge&tab=knowledge"]) {
    assert.equal(codingDestination(query, true), "knowledge");
    assert.equal(codingDestination(query, false), "sessions");
  }
});
