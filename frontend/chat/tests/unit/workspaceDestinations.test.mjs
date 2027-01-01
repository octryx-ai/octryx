import assert from "node:assert/strict";
import { test } from "node:test";
import {
  adminPanelArea, areaForRole, codingWorkspaceView, getWorkspaceDestinations, isDestinationActive,
} from "../../src/chat/workspaceDestinations.ts";
import { resolveAdminAreaForTab, resolveAdminAreaTab } from "../../src/features/navigation/adminPanelAreas.ts";
import { workspaceAreaFromKey } from "../../src/features/navigation/areaNavigation.ts";

const areasOf = (isAdmin, canReadWork) => getWorkspaceDestinations(isAdmin, canReadWork).map((item) => item.area);

test("without a Workspace or the Work role: knowledge and repository exploration, no operational destinations", () => {
  assert.deepEqual(areasOf(false, false), ["chat", "knowledge", "coding", "agents", "personal", "help"]);
  assert.equal(getWorkspaceDestinations(false, false).some((item) => item.label === "Work"), false,
    "Coding is not offered under the name of the withheld Work area");
});

test("an operator's work destinations do not grant administrator navigation", () => {
  assert.deepEqual(areasOf(false, true), ["chat", "knowledge", "work", "coding", "agents", "personal", "help"]);
});

test("the admin role alone does not offer Work", () => {
  assert.deepEqual(areasOf(true, false),
    ["chat", "knowledge", "coding", "agents", "workflows", "operations", "admin", "personal", "help"]);
});

test("administrator entries retain their existing tabs and each area has one destination", () => {
  const entries = getWorkspaceDestinations(true, true);
  assert.deepEqual(entries.map((item) => [item.area, item.label]), [
    ["chat", "Chat"], ["knowledge", "Knowledge"], ["work", "Work"], ["coding", "Coding"], ["agents", "Agents"],
    ["workflows", "Workflows"], ["operations", "Operations"], ["admin", "Admin"], ["personal", "My settings"],
    ["help", "Setup guide"],
  ]);
  assert.equal(new Set(entries.map((item) => item.label)).size, entries.length);
  // Settings, Runtime and Automation are Admin; Observability is Operations.
  assert.deepEqual(Object.fromEntries(entries.filter((item) => item.adminTab).map((item) => [item.area, item.adminTab])), {
    knowledge: "knowledgeLibrary", workflows: "workflowList", operations: "observabilityOverview", admin: "projects",
  });
});

test("a destination's page opens in its own area, and every destination has an address", () => {
  for (const item of getWorkspaceDestinations(true, true)) {
    assert.equal(workspaceAreaFromKey(item.area), item.area);
    if (!item.adminTab) continue;
    assert.equal(resolveAdminAreaForTab(item.adminTab), item.area);
    assert.equal(resolveAdminAreaTab(item.area, item.adminTab), item.adminTab, "not the area's default page");
  }
});

test("without the admin role only Knowledge names an admin page, and Workflows still opens the Agents pages", () => {
  for (const canReadWork of [false, true]) {
    const paged = getWorkspaceDestinations(false, canReadWork).filter((item) => item.adminTab);
    assert.deepEqual(paged.map((item) => [item.area, item.adminTab]), [["knowledge", "knowledgeLibrary"]]);
  }
  assert.equal(areaForRole("workflows", false, "workflowList"), "agents");
  assert.equal(areaForRole("workflows", true, "workflowList"), "workflows");
});

test("the admin panel shows an Agents builder page to an admin only; every other Agents address opens the member pages", () => {
  for (const tab of ["agents", "instructions", "skills", "effectiveSetup", "toolCatalog"]) {
    assert.equal(adminPanelArea("agents", tab, true), "agents", tab);
    assert.equal(adminPanelArea("agents", tab, false), null, tab);
  }
  for (const tab of [null, undefined, "", "adminProblems", "users", "workflowList", "nonsense"]) {
    assert.equal(adminPanelArea("agents", tab, true), null, String(tab));
  }
  for (const area of ["knowledge", "workflows", "operations", "admin"]) assert.equal(adminPanelArea(area, null, true), area);
  for (const area of ["chat", "work", "coding", "personal", "help"]) assert.equal(adminPanelArea(area, "agents", true), null);
});

test("member repository access cannot reveal operational code work through a requested or retained view", () => {
  assert.equal(codingWorkspaceView(false), "repositories");
  // Review: who manages work opens Repositories as a page of the Work menu (coding_view=repositories).
  assert.equal(codingWorkspaceView(true), "work");
});

test("exactly the destination of the open area is active", () => {
  const entries = getWorkspaceDestinations(true, true);
  for (const { area } of entries) {
    assert.deepEqual(entries.filter((item) => isDestinationActive(item, area)).map((item) => item.area), [area]);
  }
});
