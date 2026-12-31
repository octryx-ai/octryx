// Run: node --import ./tests/unit/register-ts.mjs --test tests/unit/wsSettings.test.mjs
//
// Workspace settings: the overview separates what applies here (with its origin) from what is set in the Workspace,
// says when a value may not be read, and never shows another Workspace's values. The page opens deep links, resets
// its section and focus per Workspace, and moves keyboard focus when a link in the content opens a section.
import assert from "node:assert/strict";
import { test } from "node:test";
import { createElement } from "react";
import TestRenderer from "react-test-renderer";

import { PROJECT_SETTINGS_GROUPS } from "../../src/features/projectsTab/projectSettingsSections.ts";
import { loadStubbed, stubs } from "./adminGuardStubLoader.mjs";
import { act, byTestId, load, server, text, tick } from "./settingsRenderHarness.mjs";

const PROJECT = (id, name) => ({ id, name, description: "", is_active: true, code_repositories: [] });
const LEVELS = [{ value: "internal", label: "Internal" }];
const model = (key) => ({ key, label: `Model ${key}`, allowed: true, cleared: true });

const ANSWERS = {
  "/data-classification": { levels: LEVELS, effective: "internal", source: "instance_default", instance_default: "internal" },
  "/models": { contract: { mode: "all_cleared" }, models: ["a", "b", "c", "d", "e"].map(model) },
  "/mcp-servers": { servers: [{ server_name: "docs-search", allowed: true }, { server_name: "blocked", allowed: false }] },
  "/repositories/sources": { items: [{ id: "s1", name: "docs" }] },
  "/access": { assignments: [{}, {}], group_assignments: [{}], role_assignments: [] },
  "/connectors": { connectors: [{ last_run: { state: "completed" } }, { last_run: null }] },
};
const answerWith = (overrides = {}) => (call) => {
  const key = Object.keys(ANSWERS).find((suffix) => call.url.endsWith(suffix));
  return overrides[key] ?? { status: 200, body: ANSWERS[key] };
};

async function overview(fetch, onOpenSection = () => {}) {
  const { ProjectSettingsOverview } = load("admin/components/projectsTab/ProjectSettingsOverview.tsx", { fetch, performance });
  const element = (project) => createElement(ProjectSettingsOverview, { project, onOpenSection });
  let view;
  await act(async () => { view = TestRenderer.create(element(PROJECT("w1", "Harbor"))); });
  await tick();
  return { view, show: (project) => act(async () => { view.update(element(project)); }) };
}
const row = (view, list, name) => byTestId(view, list)[0].findAll((node) => node.type === "tr")
  .find((node) => node.findAll((cell) => cell.type === "td").some((cell) => text(cell) === `Setting${name}`));
const linkIn = (node) => node.findAll((item) => item.type === "button")[0];

test("overview: values in effect name their origin; the Workspace's own settings are a separate list", async () => {
  const opened = [];
  const { view } = await overview(server(answerWith()).fetch, (section) => opened.push(section));
  assert.match(text(row(view, "workspace-effective", "Level")), /Internal.*Instance default \(Internal\)/);
  const models = row(view, "workspace-effective", "Models");
  assert.match(text(models), /Model a, Model b, Model c \+2 more.*Platform: every model cleared for the level/);
  const servers = text(row(view, "workspace-effective", "MCP servers"));
  assert.match(servers, /docs-search.*Allowed in this Workspace/);
  assert.doesNotMatch(servers, /blocked/);
  assert.match(text(row(view, "workspace-local", "Access")), /3 assignments/);
  assert.match(text(row(view, "workspace-local", "Code repositories")), /None/);
  assert.match(text(row(view, "workspace-local", "Knowledge repositories")), /1/);
  assert.match(text(row(view, "workspace-local", "Knowledge connectors")), /2 \(1 synced\)/);
  assert.equal(row(view, "workspace-local", "Models"), undefined);
  assert.equal(byTestId(view, "workspace-seat-card-link").length, 1);
  await act(async () => { linkIn(models).props.onClick(); });
  assert.deepEqual(opened, ["models"]);
  act(() => view.unmount());
});

test("overview: a narrowed model list is named as the Workspace's own choice", async () => {
  const body = { contract: { mode: "selected", selected: ["a"] }, models: [model("a")] };
  const { view } = await overview(server(answerWith({ "/models": { status: 200, body } })).fetch);
  assert.match(text(row(view, "workspace-effective", "Models")), /Model a.*Selected in this Workspace/);
  act(() => view.unmount());
});

test("overview: a refused read says No access without a link; a failed one offers Retry and recovers", async () => {
  let down = true;
  const srv = server((call) => {
    if (call.url.endsWith("/access")) return { status: 403, body: {} };
    if (down && call.url.endsWith("/models")) return { status: 500, body: {} };
    return answerWith()(call);
  });
  const { view } = await overview(srv.fetch);
  const access = row(view, "workspace-local", "Access");
  assert.match(text(access), /No access/);
  assert.equal(linkIn(access), undefined);
  const alerts = () => view.root.findAll((node) => node.props.role === "alert").map(text);
  assert.equal(alerts().length, 1, "a refusal is not an error");
  assert.match(alerts()[0], /Could not be loaded: Models\./);
  down = false;
  await act(async () => { view.root.find((node) => node.type === "button" && text(node) === "Retry").props.onClick(); });
  await tick();
  assert.deepEqual(alerts(), []);
  assert.match(text(row(view, "workspace-effective", "Models")), /Model a/);
  act(() => view.unmount());
});

test("overview: switching the Workspace drops the previous values at once", async () => {
  const srv = server(answerWith());
  const { view, show } = await overview((url, init) => (String(url).includes("w2") ? new Promise(() => {}) : srv.fetch(url, init)));
  assert.match(text(view.root), /docs-search/);
  await show(PROJECT("w2", "Lake"));
  assert.doesNotMatch(text(view.root), /docs-search|Model a|3 assignments/);
  act(() => view.unmount());
});

async function page({ isAdmin = true, requests = {} } = {}) {
  const tabs = [];
  const focused = [];
  const take = (id) => { const request = requests[id] ?? null; delete requests[id]; return request; };
  const { WorkspaceSettingsPage } = loadStubbed("admin/components/projectsTab/WorkspaceSettingsPage.tsx",
    ["/ProjectSettingsSectionContent"], {}, {
      "/adminNavigation": { useAdminNavigation: () => ({ openAdminTab: (tab) => tabs.push(tab) }) },
      "/workspaceSettingsLink": { takeWorkspaceSettingsRequest: take },
    });
  const element = (project) => createElement(WorkspaceSettingsPage, { ctx: {}, project, isAdmin, onBack: () => {} });
  let view;
  await act(async () => {
    view = TestRenderer.create(element(PROJECT("w1", "Harbor")), {
      createNodeMock: (node) => ({ focus: () => focused.push(node.props.role), scrollIntoView: () => {} }),
    });
  });
  await tick();
  const content = () => stubs(view, "ProjectSettingsSectionContent")[0].props;
  return { view, tabs, focused, content, press: (id) => act(async () => { byTestId(view, id)[0].props.onClick(); }),
    show: (project) => act(async () => { view.update(element(project)); }) };
}

test("page: every section stays reachable from the two tab rows", async () => {
  const ui = await page();
  for (const group of PROJECT_SETTINGS_GROUPS) {
    await ui.press(`workspace-group-${group.key}`);
    for (const section of group.sections) {
      await ui.press(`workspace-section-${section}`);
      assert.equal(ui.content().section, section);
    }
  }
  assert.deepEqual(ui.focused, [], "a tab click does not move focus into the panel");
  act(() => ui.view.unmount());
});

test("page: a deep link opens its section and focus; leaving the section or the Workspace resets both", async () => {
  const ui = await page({ requests: { w1: { section: "rules", focus: "classification" } } });
  assert.deepEqual([ui.content().section, ui.content().focus], ["rules", "classification"]);
  await ui.press("workspace-section-observability");
  await ui.press("workspace-section-rules");
  assert.equal(ui.content().focus, null);
  await ui.show(PROJECT("w2", "Lake"));
  assert.deepEqual([ui.content().section, ui.content().project.id], ["overview", "w2"]);
  act(() => ui.view.unmount());
});

test("page: a link inside the content moves keyboard focus to the opened section", async () => {
  const ui = await page();
  await act(async () => { ui.content().onOpenSection("models"); });
  assert.equal(ui.content().section, "models");
  assert.deepEqual(ui.focused, ["tabpanel"]);
  act(() => ui.view.unmount());
});

test("page: the platform source of a section links for platform admins only", async () => {
  const admin = await page();
  assert.equal(byTestId(admin.view, "workspace-platform-source").length, 0, "the overview names origins itself");
  await admin.press("workspace-group-ai");
  await admin.press("workspace-platform-link");
  assert.deepEqual(admin.tabs, ["modelCatalog"]);
  act(() => admin.view.unmount());

  const member = await page({ isAdmin: false });
  await member.press("workspace-group-ai");
  assert.equal(byTestId(member.view, "workspace-platform-link").length, 0);
  assert.match(text(byTestId(member.view, "workspace-platform-source")[0]), /Managed by platform admins/);
  act(() => member.view.unmount());
});
