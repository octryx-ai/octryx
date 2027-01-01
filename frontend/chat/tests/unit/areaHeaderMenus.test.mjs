// Run: node --import ./tests/unit/register-ts.mjs --test tests/unit/areaHeaderMenus.test.mjs
//
// The header bar and the compact menu: pinned areas, the searchable "All areas" switcher, Ctrl/Cmd+K, focus, language.
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import vm from "node:vm";
import { createRequire } from "node:module";
import { fileURLToPath } from "node:url";
import { test } from "node:test";
import { createElement } from "react";
import TestRenderer from "react-test-renderer";

const require = createRequire(import.meta.url);
const ts = require("typescript");
const { act } = TestRenderer;
globalThis.IS_REACT_ACT_ENVIRONMENT = true;
const SRC = fileURLToPath(new URL("../../src/", import.meta.url));
const text = (node) => (typeof node === "string" ? node : (node.children ?? []).map(text).join(""));
const noop = () => {};

const STUBS = {
  ChatShellIcons: { ThemeIcon: () => null },
  CompanionHost: { CompanionLogoTrigger: () => null },
  GlobalWorkspaceSwitch: { GlobalWorkspaceSwitch: () => null },
  useActiveWorkspace: { useActiveWorkspace: () => [""] },
  useSetupProgress: { useSetupProgress: () => "Setup: 2 of 5 done" },
  personalSettingsTab: { openPersonalTab: noop },
};

function page({ platform = "Win32" } = {}) {
  const listeners = [];
  const store = new Map();
  const composer = { name: "composer", isConnected: true, focus() { document.activeElement = composer; } };
  const document = {
    body: {}, documentElement: {}, activeElement: composer, modal: null,
    querySelector: () => document.modal,
    addEventListener: (type, fn, capture = false) => listeners.push({ type, fn, capture }),
    removeEventListener: (type, fn, capture = false) => {
      const index = listeners.findIndex((entry) => entry.type === type && entry.fn === fn && entry.capture === capture);
      if (index >= 0) listeners.splice(index, 1);
    },
  };
  const window = { localStorage: { getItem: (key) => store.get(key) ?? null, setItem: (key, value) => store.set(key, value) } };
  const cache = new Map();
  const loadFile = (file) => {
    if (cache.has(file)) return cache.get(file).exports;
    const { outputText } = ts.transpileModule(fs.readFileSync(file, "utf8"), {
      compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022, jsx: ts.JsxEmit.ReactJSX, esModuleInterop: true },
    });
    const module = { exports: {} };
    cache.set(file, module);
    vm.runInNewContext(outputText, {
      module, exports: module.exports, console, URL, URLSearchParams, window, document, navigator: { platform },
      require: (name) => {
        if (name.endsWith(".css")) return {};
        if (!name.startsWith(".")) return require(name);
        const base = path.resolve(path.dirname(file), name);
        if (STUBS[path.basename(base)]) return STUBS[path.basename(base)];
        for (const ext of [".tsx", ".ts", "/index.ts"]) if (fs.existsSync(base + ext)) return loadFile(base + ext);
        return require(name);
      },
    });
    return module.exports;
  };
  const press = (key, fields = {}) => {
    const event = { key, target: composer, defaultPrevented: false, stopped: false,
      preventDefault() { event.defaultPrevented = true; }, stopPropagation() { event.stopped = true; }, ...fields };
    act(() => { for (const { type, fn } of [...listeners]) if (type === "keydown") fn(event); });
    return event;
  };
  return { document, composer, listeners, press, load: (relative) => loadFile(path.join(SRC, relative)) };
}

function mount(env, component, props, { onScreen = true } = {}) {
  const createNodeMock = (element) => {
    const node = { name: element.props["data-testid"] ?? element.props.type ?? element.type, isConnected: true, open: false,
      focus() { env.document.activeElement = node; }, contains: (target) => target === node,
      getClientRects: () => (onScreen ? [{}] : []), querySelector: () => null };
    return node;
  };
  let view;
  act(() => { view = TestRenderer.create(createElement(component, props), { createNodeMock }); });
  return view;
}

const railProps = (fields = {}) => ({
  activeBranding: { app_name: "", logo_url: "", logo_svg: "" }, activeArea: "chat", brandFallbackLabel: "O", chatTheme: "dark",
  currentUserIsAdmin: true, currentUserCanReadWork: true, currentUserEmail: "dana@example.org", currentUserName: "dana",
  openSettingsTab: noop, onOpenHelp: noop, profileDropdownOpen: false, setActiveArea: noop, setChatTheme: noop,
  setProfileDropdownOpen: noop, ...fields,
});
const compactProps = (fields = {}) => ({ activeArea: "chat", isAdmin: true, canReadWork: true, canManageWork: true,
  onSelectArea: noop, onSelectAdminTab: noop, ...fields });

const byId = (view, id) => view.root.findAll((node) => typeof node.type === "string" && node.props["data-testid"] === id);
const click = (view, id) => act(() => byId(view, id)[0].props.onClick());
const pins = (view) => view.root.findAll((node) => node.type === "span" && node.props.className === "area-rail__label").map(text);
const offered = (view, prefix) => view.root
  .findAll((node) => typeof node.type === "string" && String(node.props["data-testid"]).startsWith(prefix))
  .map((node) => node.props["data-testid"].slice(prefix.length));
const search = (view, value) => act(() => view.root.findByProps({ type: "search" }).props.onChange({ target: { value } }));

test("the header pins four areas and adds the open one; without projects it still navigates", () => {
  const env = page();
  const { AreaRail } = env.load("chat/AreaRail.tsx");
  const opened = [];
  const view = mount(env, AreaRail, railProps({ setActiveArea: (area) => opened.push(area) }));
  assert.deepEqual(pins(view), ["Chat", "Knowledge", "Work", "Coding"]);
  act(() => view.root.findByProps({ title: "Work" }).props.onClick());
  assert.deepEqual(opened, ["work"]);
  act(() => view.update(createElement(AreaRail, railProps({ activeArea: "operations" }))));
  assert.deepEqual(pins(view), ["Chat", "Knowledge", "Work", "Coding", "Operations"]);
  assert.equal(view.root.findByProps({ "aria-current": "page" }).props["aria-label"], "Operations");
  act(() => view.update(createElement(AreaRail, railProps({ currentUserIsAdmin: false, currentUserCanReadWork: false }))));
  assert.deepEqual(pins(view), ["Chat", "Knowledge", "Coding"]);
  act(() => view.unmount());
  assert.equal(env.listeners.length, 0, "no listener outlives the bar");
});

test("All areas lists what the role is offered, finds names in both languages and opens the real page", () => {
  const env = page();
  const { AreaRail } = env.load("chat/AreaRail.tsx");
  const tabs = [];
  const view = mount(env, AreaRail, railProps({ openSettingsTab: (...args) => tabs.push(args) }));
  click(view, "area-switcher");
  const directory = env.load("chat/areaDirectory.ts").areaDirectory(true, true, "en");
  assert.deepEqual(offered(view, "area-switcher-"), Array.from(directory, (item) => item.area));
  search(view, "betrieb");
  assert.deepEqual(offered(view, "area-switcher-"), ["operations"]);
  click(view, "area-switcher-operations");
  assert.deepEqual(tabs, [[directory.find((item) => item.area === "operations").adminTab]]);
  assert.equal(byId(view, "area-switcher")[0].props["aria-expanded"], false);
  assert.equal(env.document.activeElement.name, "area-switcher");

  act(() => view.update(createElement(AreaRail, railProps({ currentUserIsAdmin: false }))));
  click(view, "area-switcher");
  const areas = offered(view, "area-switcher-");
  assert.ok(areas.includes("agents") && areas.includes("help"));
  assert.ok(!areas.includes("operations") && !areas.includes("admin"));
  search(view, "operations");
  assert.deepEqual(offered(view, "area-switcher-"), [], "search never offers a withheld area");
  assert.equal(text(view.root.findByProps({ role: "status" })), "No matching areas or pages");
  act(() => view.unmount());
});

test("Ctrl+K opens the switcher on the search; Escape closes only it and returns focus", () => {
  const env = page();
  const view = mount(env, env.load("chat/AreaRail.tsx").AreaRail, railProps());
  const expanded = () => byId(view, "area-switcher")[0].props["aria-expanded"];
  env.press("k", { ctrlKey: true, defaultPrevented: true });
  assert.equal(expanded(), false, "an editor that used the keys keeps them");
  env.document.modal = {};
  env.press("k", { ctrlKey: true });
  assert.equal(expanded(), false, "not under an open dialog");
  env.document.modal = null;
  assert.equal(env.press("k", { ctrlKey: true }).defaultPrevented, true);
  assert.equal(expanded(), true);
  assert.equal(env.document.activeElement.name, "search");
  assert.equal(env.press("Escape").stopped, true);
  assert.equal(expanded(), false);
  assert.equal(env.document.activeElement, env.composer);
  act(() => view.unmount());
});

test("a Mac uses Cmd+K, and the bar that is off screen ignores the keys", () => {
  const mac = page({ platform: "MacIntel" });
  const view = mount(mac, mac.load("chat/AreaRail.tsx").AreaRail, railProps());
  assert.equal(mac.press("k", { ctrlKey: true }).defaultPrevented, false);
  assert.equal(mac.press("k", { metaKey: true }).defaultPrevented, true);
  act(() => view.unmount());

  const env = page();
  const hidden = mount(env, env.load("chat/AreaRail.tsx").AreaRail, railProps(), { onScreen: false });
  assert.equal(env.press("k", { ctrlKey: true }).defaultPrevented, false);
  act(() => hidden.unmount());
});

test("arrow keys move through the entries, Enter opens the first match, other controls keep their keys", () => {
  const { onAreaMenuKeyDown } = page().load("chat/areaMenuKeyboard.ts");
  const log = [];
  const items = ["a", "b"].map((name) => ({ focus: () => log.push(`focus ${name}`), click: () => log.push(`click ${name}`) }));
  const field = { value: "", focus: () => log.push("focus search") };
  const key = (name, target) => {
    const event = { key: name, target, nativeEvent: { isComposing: false }, prevented: false, preventDefault() { event.prevented = true; },
      currentTarget: { querySelectorAll: () => items, querySelector: () => field } };
    onAreaMenuKeyDown(event);
    return event.prevented;
  };
  key("ArrowDown", field);
  key("ArrowUp", field);
  key("ArrowDown", items[1]);
  key("End", items[0]);
  assert.deepEqual(log.splice(0), ["focus a", "focus b", "focus a", "focus b"]);
  key("Enter", field);
  assert.deepEqual(log, [], "an empty search opens nothing");
  field.value = "x";
  key("Enter", field);
  key("w", items[0]);
  assert.deepEqual(log.splice(0), ["click a", "focus search"]);
  assert.equal(key("ArrowDown", { name: "language select" }), false);
  assert.deepEqual(log, []);
});

test("the compact menu keeps Work and Coding pages apart and their links and roles", () => {
  const env = page();
  const { CompactAreaMenu } = env.load("chat/CompactAreaMenu.tsx");
  const opened = [];
  const view = mount(env, CompactAreaMenu, compactProps({ onSelectArea: (...args) => opened.push(args) }));
  const order = offered(view, "compact-");
  const between = (from, to) => order.slice(order.indexOf(from) + 1, order.indexOf(to));
  assert.deepEqual(between("area-work", "area-coding"), ["work-board", "work-changePlans", "work-runs", "work-epics", "work-flows", "work-intake"]);
  assert.deepEqual(between("area-coding", "area-agents"), ["work-sessions", "work-map", "work-repositories", "work-rules", "work-knowledge"]);
  assert.deepEqual(between("area-agents", "area-workflows"), ["agents-clients", "agents-install", "agents-classification",
    "agents-policy", "agents-agents", "agents-skills", "agents-toolCatalog"]);
  assert.deepEqual(between("area-workflows", "area-operations"), ["workflows-schedulers", "workflows-tasks"],
    "its own pages and no Agents page");
  assert.equal(order.filter((id) => id.startsWith("admin-")).length, 6);
  click(view, "compact-work-changePlans");
  click(view, "compact-work-map");
  click(view, "compact-work-repositories");
  assert.equal(JSON.stringify(opened), JSON.stringify([["work", { work_view: "plans" }], ["coding", { coding_view: "map" }], ["coding", { coding_view: "repositories" }]]));

  act(() => view.update(createElement(CompactAreaMenu, compactProps({ isAdmin: false, canManageWork: false }))));
  const reader = offered(view, "compact-");
  for (const id of ["work-intake", "work-sessions", "work-rules", "work-knowledge", "area-admin", "area-operations"]) assert.ok(!reader.includes(id), id);
  assert.ok(reader.includes("work-map"));
  assert.ok(reader.includes("work-repositories") && !reader.some((id) => id.startsWith("admin-")));
  assert.deepEqual(reader.filter((id) => id.startsWith("agents-")),
    ["agents-clients", "agents-install", "agents-classification", "agents-policy"], "no builder page for a member");
  assert.ok(!reader.some((id) => id.startsWith("workflows-")), "no Workflows page for a member");
  act(() => view.unmount());
});

test("the compact menu opens Schedules and Actions, whose sidebar is hidden on a phone", () => {
  const env = page();
  const tabs = [];
  const view = mount(env, env.load("chat/CompactAreaMenu.tsx").CompactAreaMenu, compactProps({ onSelectAdminTab: (tab) => tabs.push(tab) }));
  assert.equal(text(byId(view, "compact-workflows-schedulers")[0]), "Schedules");
  assert.equal(text(byId(view, "compact-workflows-tasks")[0]), "Actions");
  click(view, "compact-workflows-schedulers");
  click(view, "compact-workflows-tasks");
  assert.deepEqual(tabs, ["schedulers", "tasks"]);
  act(() => view.unmount());
});

test("the compact search finds a page under an area that does not match; Ctrl+K and Escape work there", () => {
  const env = page();
  const view = mount(env, env.load("chat/CompactAreaMenu.tsx").CompactAreaMenu, compactProps());
  search(view, "plane");
  assert.deepEqual(offered(view, "compact-"), ["work-changePlans", "workflows-schedulers"], "Pläne and Zeitpläne");
  env.press("k", { ctrlKey: true });
  assert.equal(env.document.activeElement.name, "search");
  let stopped = false;
  act(() => view.root.findByType("details").props.onKeyDown({ key: "Escape", preventDefault: noop, stopPropagation() { stopped = true; } }));
  assert.equal(stopped, true);
  assert.equal(env.document.activeElement, env.composer);
  act(() => view.unmount());
});

test("the German compact menu names every Work and Coding page as the page does, and finds it in both languages", () => {
  const env = page();
  act(() => env.load("i18n/index.ts").setLocale("de"));
  const { WORK_AREA_ENTRIES } = env.load("chat/work/workAreaMenu.ts");
  const { workEntryText } = env.load("chat/work/workNavText.ts");
  const view = mount(env, env.load("chat/CompactAreaMenu.tsx").CompactAreaMenu, compactProps());
  for (const entry of WORK_AREA_ENTRIES) {
    const name = workEntryText("de", entry);
    assert.equal(text(byId(view, `compact-work-${entry.key}`)[0]), name);
    for (const query of [name, entry.label]) {
      search(view, query);
      assert.ok(offered(view, "compact-").includes(`work-${entry.key}`), `"${query}" finds ${entry.host}:${entry.key}`);
    }
    search(view, "");
  }
  act(() => view.unmount());
});

test("both menus follow a language change", () => {
  const env = page();
  const rail = mount(env, env.load("chat/AreaRail.tsx").AreaRail, railProps({ profileDropdownOpen: true }));
  const compact = mount(env, env.load("chat/CompactAreaMenu.tsx").CompactAreaMenu, compactProps());
  assert.equal(byId(rail, "area-switcher")[0].props["aria-label"], "All areas");
  act(() => env.load("i18n/index.ts").setLocale("de"));
  assert.equal(byId(rail, "area-switcher")[0].props["aria-label"], "Alle Bereiche");
  assert.deepEqual(pins(rail), ["Chat", "Wissen", "Arbeit", "Coding"]);
  assert.equal(byId(rail, "rail-setup-progress")[0].props["aria-label"], "Setup 2/5 · Einrichtung: 2 von 5 erledigt · Einrichtungsanleitung öffnen");
  assert.ok(rail.root.findAllByProps({ className: "profile-dropdown__item" }).map(text).includes("Meine Einstellungen"));
  assert.equal(compact.root.findByType("summary").props["aria-label"], "Navigationsmenü: Chat");
  assert.equal(text(byId(compact, "compact-work-changePlans")[0]), "Pläne");
  assert.equal(text(byId(compact, "compact-agents-clients")[0]), "Verbundene Clients");
  assert.equal(text(byId(compact, "compact-agents-agents")[0]), "Agenten verwalten");
  assert.equal(text(byId(compact, "compact-workflows-schedulers")[0]), "Zeitpläne");
  assert.equal(text(byId(compact, "compact-workflows-tasks")[0]), "Aktionen");
  for (const view of [rail, compact]) {
    assert.equal(view.root.findAllByType("select").length, 1);
    act(() => view.unmount());
  }
});
