// One visible Workflows entry; its sub-pages stay reachable.
import assert from "node:assert/strict";
import { test } from "node:test";
import { createElement } from "react";
import TestRenderer from "react-test-renderer";
import * as areas from "../../src/features/navigation/adminPanelAreas.ts";
import { act, load, text } from "./renderGuardHarness.mjs";

const ADVANCED = ["workflowChecks", "workflowDesigner"];

test("the final nav shows exactly the approved entries, with one Workflows entry and no separate Canvas", () => {
  // The Canvas is the Workflows page's main view, no reference page.
  const groupsOf = (area) => areas.ADMIN_AREA_CONFIGS[area].groups.map((group) => [
    group.label,
    group.tabs.filter((ref) => !ref.hidden).map((ref) => ref.label),
  ]);
  assert.deepEqual(groupsOf("workflows"), [["Design", ["Workflows"]], ["Automation", ["Schedules", "Actions"]]]);
  // The builder part of the Agents menu. Instructions and Effective setup left the navigation for
  // Admin › Rules; their links still open them.
  assert.deepEqual(groupsOf("agents"), [
    ["Build", ["Agents", "Skills"]],
    ["Reference", ["Tools"]],
  ]);
  const pages = (area) => areas.listAdminAreaTabRefs(area).map((ref) => ref.id);
  assert.deepEqual(pages("workflows"), ["workflowList", "workflowChecks", "workflowDesigner", "schedulers", "tasks"]);
  assert.deepEqual(pages("agents"), ["agents", "instructions", "skills", "effectiveSetup", "toolCatalog"]);
});

test("advanced pages keep their route IDs and deep links and select Workflows in the sidebar", () => {
  for (const tab of ADVANCED) {
    assert.equal(areas.resolveAdminAreaForTab(tab), "workflows");
    assert.equal(areas.resolveAdminAreaTab("workflows", tab), tab, `${tab} still opens by deep link`);
    assert.equal(areas.resolveAdminAreaTab("workflows", tab, false), tab, `${tab} visibility is unchanged for members`);
    assert.equal(areas.resolveAdminSidebarTab("workflows", tab), "workflowList");
  }
  assert.equal(areas.resolveAdminSidebarTab("workflows", "workflowList"), "workflowList");
  assert.equal(areas.resolveAdminAreaTab("workflows", "agents"), "workflowList", "an agent page never renders under Workflows");
  // An unknown page id names no page: the area opens on its default page.
  for (const retired of ["flowBuilder", "workflowDefinitions", "movedItems"]) {
    assert.equal(areas.resolveAdminAreaTab("workflows", retired), areas.ADMIN_AREA_CONFIGS.workflows.defaultTab);
  }
});

test("the shell keeps Workflows selected while an advanced page is open", () => {
  const entry = (id, label) => ({ id, label, icon: null });
  const groups = [
    { label: "Agents", tabs: [entry("agents", "Agents")] },
    { label: "Workflows", tabs: [entry("workflowList", "Workflows")] },
  ];
  const { AdminPanelShell } = load("admin/components/AdminPanelShell.tsx", {
    adminPanelAreaTabGroups: { getAdminAreaTabGroups: () => groups },
    AdminEntryTabs: { AdminEntryTabs: () => null },
    activeWorkspaceName: { useActiveWorkspaceName: () => "", areaWithWorkspace: (area) => area },
  });
  const opened = [];
  let view;
  act(() => {
    view = TestRenderer.create(
      createElement(AdminPanelShell, { area: "workflows", tab: "workflowDesigner", setTab: (tab) => opened.push(tab), currentTabLabel: "Workflow designer" }, "body"),
    );
  });
  const workflows = view.root.findAllByType("button").find((button) => text(button) === "Workflows");
  assert.match(workflows.props.className, /admin-panel__tab--active/);
  assert.equal(workflows.props["aria-current"], "location");
  const agents = view.root.findAllByType("button").find((button) => text(button) === "Agents");
  assert.doesNotMatch(agents.props.className, /admin-panel__tab--active/);
  assert.match(text(view.root.findByProps({ className: "page-header__eyebrow" })), /Workflows/);
  act(() => workflows.props.onClick());
  assert.deepEqual(opened, ["workflowList"]);
  act(() => view.update(createElement(AdminPanelShell, { area: "workflows", tab: "workflowList", setTab() {}, currentTabLabel: "Workflows" }, "body")));
  assert.equal(view.root.findAllByType("button").find((button) => text(button) === "Workflows").props["aria-current"], "page");
  act(() => view.unmount());
});
