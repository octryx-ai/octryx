// Page results in the two area menus: a page is listed once, and opening it leaves the focus on the menu's trigger.
import assert from "node:assert/strict";
import { existsSync, readdirSync, readFileSync } from "node:fs";
import { test } from "node:test";
import { createElement } from "react";
import TestRenderer from "react-test-renderer";
import { readPersonalTab } from "../../src/chat/devices/personalSettingsTab.ts";
import { areaTarget, withoutShownPages } from "../../src/chat/shortcutTargets.ts";
import { getWorkspaceDestinations } from "../../src/chat/workspaceDestinations.ts";
import { createPageFinder } from "../../src/features/extensions/pageFinderRegistry.ts";
import { findPageRoute } from "../../src/features/extensions/pageFinderRoutes.ts";
import { act, load, noop } from "./renderGuardHarness.mjs";

const SRC = new URL("../../src/", import.meta.url);
const source = (relative) => readFileSync(new URL(relative, SRC), "utf8");
const modules = readdirSync(new URL("modules/", SRC))
  .map((name) => new URL(`modules/${name}/navigation.contribution.ts`, SRC)).filter((file) => existsSync(file));
const finder = createPageFinder((await Promise.all(modules.map((file) => import(file.href)))).map((module) => module.contribution));

const ADMIN = { isAdmin: true, canReadWork: true, canManageWork: true };
const MEMBER = { isAdmin: false, canReadWork: true, canManageWork: false };

function openMenu(kind, { access = ADMIN, activeArea = "chat" } = {}) {
  const listeners = [];
  const composer = { name: "composer", isConnected: true };
  const document = {
    body: {}, documentElement: {}, activeElement: composer, querySelector: () => null,
    addEventListener: (type, fn) => listeners.push({ type, fn }),
    removeEventListener: (type, fn) => {
      const index = listeners.findIndex((entry) => entry.type === type && entry.fn === fn);
      if (index >= 0) listeners.splice(index, 1);
    },
  };
  composer.focus = () => { document.activeElement = composer; };
  const globals = { document, navigator: { platform: "Win32" } };
  // One copy of each module that holds a React context or the language, shared by the test and the menu.
  const stubs = {
    index: load("i18n/index.ts", {}, globals),
    shortcutContext: load("chat/shortcutContext.ts", {}, globals),
    pageFinder: load("features/extensions/pageFinder.ts", {}, globals),
    CompanionHost: { CompanionLogoTrigger: () => null },
    GlobalWorkspaceSwitch: { GlobalWorkspaceSwitch: () => null },
  };
  const opened = [];
  const host = { ...access, workspaceId: "w1", open: (page) => opened.push([page.id, document.activeElement.name]) };
  const destinations = load("chat/areaDirectory.ts", stubs, globals).areaDirectory(access.isAdmin, access.canReadWork, "en");
  const menu = kind === "header"
    ? createElement(load("chat/AreaSwitcher.tsx", stubs, globals).AreaSwitcher,
      { destinations, current: destinations.find((item) => item.area === activeArea), onOpen: noop })
    : createElement(load("chat/CompactAreaMenu.tsx", stubs, globals).CompactAreaMenu,
      { ...access, activeArea, onSelectArea: noop, onSelectAdminTab: noop });
  const createNodeMock = (element) => {
    const node = { name: element.props["data-testid"] ?? element.props.type ?? element.type, isConnected: true, open: false,
      focus() { document.activeElement = node; }, contains: (target) => target === node, getClientRects: () => [{}] };
    return node;
  };
  let view;
  act(() => {
    view = TestRenderer.create(createElement(stubs.shortcutContext.Host.Provider, { value: host },
      createElement(stubs.pageFinder.PageFinderContext.Provider, { value: finder }, menu)), { createNodeMock });
  });
  const shortcut = { key: "k", ctrlKey: true, preventDefault: noop };
  act(() => { for (const { type, fn } of [...listeners]) if (type === "keydown") fn(shortcut); });
  assert.equal(document.activeElement.name, "search", "opened from the composer");
  const field = () => view.root.findByProps({ type: "search" });
  const buttons = () => view.root.findAll((node) => node.type === "button" && node.props["data-page-id"]);
  return {
    document, opened, field, view,
    setLocale: (locale) => act(() => stubs.index.setLocale(locale)),
    find(query) {
      act(() => field().props.onChange({ target: { value: query } }));
      return buttons().map((button) => button.props["data-page-id"]);
    },
    open: (id) => act(() => buttons().find((button) => button.props["data-page-id"] === id).props.onClick()),
    close: () => act(() => view.unmount()),
  };
}

function expectPages(menu, query, { listed = [], hidden = [] }) {
  const found = menu.find(query);
  for (const id of listed) assert.ok(found.includes(id), `"${query}" lists ${id}`);
  for (const id of hidden) assert.ok(!found.includes(id), `"${query}" does not repeat ${id}`);
}

test("the header search does not repeat the page a shown area opens", () => {
  const menu = openMenu("header");
  expectPages(menu, "knowledge", { listed: ["knowledge.explore"], hidden: ["knowledge.search"] });
  expectPages(menu, "operations", { listed: ["operations.live"], hidden: ["operations.overview"] });
  expectPages(menu, "workflow", { listed: ["work.flows"], hidden: ["workflows.list"] });
  expectPages(menu, "setup", { hidden: ["help.setup"] });
  expectPages(menu, "chat", { hidden: ["chat.conversations"] });
  expectPages(menu, "settings", { listed: ["personal.profile"], hidden: ["personal.devices"] });
  expectPages(menu, "agents", { listed: ["agents.builder"], hidden: ["agents.clients"] });
  expectPages(menu, "coding", { listed: ["coding.rules"], hidden: ["coding.sessions"] });
  expectPages(menu, "work", { listed: ["work.board"], hidden: ["work.runs"] });
  expectPages(menu, "dashboard", { listed: ["operations.overview"] });
  menu.close();
});

test("the open area stays on its page, so its default page is still offered", () => {
  const menu = openMenu("header", { activeArea: "work" });
  expectPages(menu, "work", { listed: ["work.runs"] });
  menu.close();
});

test("a member's Coding area is the repository list", () => {
  const menu = openMenu("header", { access: MEMBER });
  expectPages(menu, "cod", { hidden: ["coding.repositories"] });
  expectPages(menu, "git", { listed: ["coding.repositories"] });
  menu.close();
});

test("the compact search does not repeat its own page entries under another name", () => {
  const menu = openMenu("compact");
  expectPages(menu, "work item", { listed: ["work.table"], hidden: ["work.board"] });
  expectPages(menu, "knowledge", { listed: ["knowledge.explore"], hidden: ["knowledge.search"] });
  expectPages(menu, "tickets", { listed: ["work.board"] });
  expectPages(menu, "agents", { hidden: ["agents.clients", "agents.builder"] });
  menu.close();
});

for (const [kind, trigger] of [["header", "area-switcher"], ["compact", "summary"]]) {
  test(`opening a page from the ${kind} menu moves the focus to its trigger first`, () => {
    const menu = openMenu(kind);
    menu.find("explore");
    menu.open("knowledge.explore");
    assert.deepEqual(menu.opened, [["knowledge.explore", trigger]]);
    assert.equal(menu.document.activeElement.name, trigger);
    menu.close();
  });
}

test("the header search is named for areas and pages in both languages", () => {
  const menu = openMenu("header");
  const status = () => menu.view.root.findByProps({ role: "status" }).children.join("");
  assert.equal(menu.field().props["aria-label"], "Search areas and pages");
  assert.deepEqual(menu.find("zzzz"), []);
  assert.equal(status(), "No matching areas or pages");
  menu.setLocale("de");
  assert.equal(menu.field().props["aria-label"], "Bereiche und Seiten suchen");
  assert.equal(menu.field().props.placeholder, "Bereiche und Seiten suchen");
  assert.equal(status(), "Keine passenden Bereiche oder Seiten");
  menu.close();
});

test("every area's default page is a real page and the one the area opens", () => {
  for (const { isAdmin, canReadWork, canManageWork } of [ADMIN, MEMBER]) {
    for (const item of getWorkspaceDestinations(isAdmin, canReadWork)) {
      const { area, params } = areaTarget(item, undefined, canManageWork);
      assert.ok(findPageRoute(area, params), area);
    }
  }
  assert.equal(readPersonalTab("?area=personal"), areaTarget({ area: "personal", label: "" }, undefined, false).params.tab);
  const { agents_view: agentsView } = areaTarget({ area: "agents", label: "" }, undefined, false).params;
  assert.ok(source("chat/agents/AgentsAreaWorkspace.tsx").includes(`readUrlAgentsView(window.location.search) ?? "${agentsView}"`));
});

test("pages are compared by area and all params, whatever their order", () => {
  const page = { area: "work", params: { a: "1", b: "2" } };
  assert.deepEqual(withoutShownPages([page], [{ area: "work", params: { b: "2", a: "1" } }]), []);
  assert.deepEqual(withoutShownPages([page, { ...page }], []), [page]);
  assert.deepEqual(withoutShownPages([page], [{ area: "coding", params: page.params }, { area: "work", params: { a: "1" } }]), [page]);
});

test("the setup button has the touch size on a coarse pointer", () => {
  const coarse = source("chat/area-switcher.css").split("@media (pointer: coarse)")[1];
  const rule = /\.area-rail \.area-rail__setup \{([^}]*)\}/.exec(coarse)?.[1] ?? "";
  assert.match(rule, /min-width: var\(--ds-control-touch\)/);
  assert.match(rule, /min-height: var\(--ds-control-touch\)/);
});
