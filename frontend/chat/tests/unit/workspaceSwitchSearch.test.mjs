// Run: node --import ./tests/unit/register-ts.mjs --test tests/unit/workspaceSwitchSearch.test.mjs
//
// The Workspace switch names the active Workspace, marks it in the menu and offers a search once there are more than
// five options. Global stays a section of its own, for administrators only.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { createElement } from "react";
import TestRenderer from "react-test-renderer";

import { act, load, text } from "./renderGuardHarness.mjs";

const NAMES = ["Alpha", "Beta", "Gamma", "Delta", "Epsilon", "Zeta"];
const projects = (count) => NAMES.slice(0, count).map((name) => ({ id: `ws-${name.toLowerCase()}`, name }));

function mount(props) {
  const target = new EventTarget();
  const document = { activeElement: null, documentElement: {} };
  const window = {
    location: { href: "https://octryx.test/chat?workspace_id=ws-beta", search: "?workspace_id=ws-beta" },
    history: { state: null, replaceState(_state, _title, next) { window.location = { href: next, search: new URL(next).search }; } },
    localStorage: { getItem: () => null, setItem() {} },
    addEventListener: (...args) => target.addEventListener(...args),
    removeEventListener: (...args) => target.removeEventListener(...args),
    dispatchEvent: (event) => target.dispatchEvent(event),
  };
  const node = (name, more = {}) => {
    const element = { name, getAttribute: () => null, focus: () => { document.activeElement = element; }, ...more };
    return element;
  };
  const button = node("button");
  const search = node("search");
  let view;
  const all = (match) => view.root.findAll((entry) => typeof entry.type === "string" && match(entry));
  const items = () => all((entry) => entry.props.role === "menuitemradio");
  const elements = new Map();
  const elementOf = (item) => {
    const id = item.props["data-testid"].replace("global-workspace-item-", "");
    if (!elements.has(id)) {
      elements.set(id, node(id, {
        getAttribute: () => String(id === "ws-beta"),
        click: () => items().find((entry) => entry.props["data-testid"].endsWith(id)).props.onClick(),
      }));
    }
    return elements.get(id);
  };
  const menu = node("menu", { querySelectorAll: () => items().map(elementOf) });
  const { GlobalWorkspaceSwitch } = load("chat/workspace/GlobalWorkspaceSwitch.tsx", {}, { window, document, CustomEvent });
  act(() => {
    view = TestRenderer.create(createElement(GlobalWorkspaceSwitch, props), {
      createNodeMock: ({ type, props: own }) => (type === "button" ? button : type === "input" ? search
        : own.role === "menu" ? menu : { contains: () => true }),
    });
  });
  const input = () => all((entry) => entry.type === "input")[0];
  const send = (entry, key, more = {}) => {
    let prevented = false;
    act(() => entry.props.onKeyDown({ key, nativeEvent: {}, preventDefault: () => { prevented = true; }, ...more }));
    return prevented;
  };
  return {
    all, items, input,
    trigger: () => all((entry) => entry.props["aria-haspopup"] === "menu")[0],
    toggle: () => act(() => all((entry) => entry.props["aria-haspopup"] === "menu")[0].props.onClick()),
    type: (value) => act(() => input().props.onChange({ target: { value } })),
    searchKey: (key, more) => send(input(), key, more),
    menuKey: (key, more) => send(all((entry) => entry.props.role === "menu")[0], key, more),
    escape: () => act(() => { target.dispatchEvent(Object.assign(new Event("keydown"), { key: "Escape" })); }),
    ids: () => items().map((item) => item.props["data-testid"].replace("global-workspace-item-", "")),
    status: () => text(all((entry) => entry.props.role === "status")[0]),
    focused: () => document.activeElement?.name,
    unmount: () => act(() => view.unmount()),
  };
}

test("the button shows initials, name and chevron; only the active Workspace carries the check", () => {
  const page = mount({ projects: projects(3) });
  assert.equal(text(page.trigger()), "BE Beta");
  assert.equal(page.trigger().findAllByType("svg").length, 1);
  page.toggle();
  assert.deepEqual(page.items().map((item) => item.findAllByType("svg").length), [0, 1, 0]);
  assert.deepEqual(page.items().map((item) => item.props["aria-checked"]), [false, true, false]);
  page.unmount();
});

test("search appears above five options, Global counted", () => {
  for (const [count, allowGlobal, expected] of [[5, false, false], [6, false, true], [4, true, false], [5, true, true]]) {
    const page = mount({ projects: projects(count), allowGlobal });
    page.toggle();
    assert.equal(Boolean(page.input()), expected, `${count} Workspaces, Global ${allowGlobal}`);
    page.unmount();
  }
});

test("search filters by name, says when nothing matches and starts empty after closing", () => {
  const page = mount({ projects: projects(6) });
  page.toggle();
  page.type("  ETA ");
  assert.deepEqual(page.ids(), ["ws-beta", "ws-zeta"]);
  assert.equal(page.status(), "");
  page.type("nothing");
  assert.deepEqual(page.ids(), []);
  assert.equal(page.status(), "No matching workspaces");
  page.escape();
  assert.equal(page.input(), undefined);
  assert.equal(page.focused(), "button");
  page.toggle();
  assert.equal(page.input().props.value, "");
  assert.equal(page.ids().length, 6);
  page.unmount();
});

test("typing in the list moves to the search; shortcuts do not", () => {
  const page = mount({ projects: projects(6) });
  page.toggle();
  assert.equal(page.focused(), "ws-beta");
  page.menuKey("c", { metaKey: true });
  assert.equal(page.focused(), "ws-beta");
  assert.equal(page.menuKey("g"), false, "the typed letter reaches the search");
  assert.equal(page.focused(), "search");
  page.unmount();
});

test("search keys: arrows enter the list, Home stays in the text, Tab closes", () => {
  const page = mount({ projects: projects(6) });
  page.toggle();
  assert.equal(page.searchKey("ArrowDown"), true);
  assert.equal(page.focused(), "ws-alpha");
  assert.equal(page.searchKey("ArrowUp"), true);
  assert.equal(page.focused(), "ws-zeta");
  assert.equal(page.searchKey("Home"), false);
  assert.equal(page.searchKey("Tab"), false);
  assert.equal(page.input(), undefined);
  assert.equal(page.focused(), "button");
  page.unmount();
});

test("Enter chooses the only match, never one of several and not while composing", () => {
  const page = mount({ projects: projects(6) });
  page.toggle();
  page.type("eta");
  page.searchKey("Enter");
  assert.ok(page.input(), "two matches: nothing is chosen");
  page.type("gam");
  page.searchKey("Enter", { nativeEvent: { isComposing: true } });
  assert.ok(page.input(), "composing: nothing is chosen");
  page.searchKey("Enter");
  assert.equal(page.input(), undefined);
  assert.match(page.trigger().props["aria-label"], /Gamma/);
  page.unmount();
});

test("Global is a separate section for administrators only and can be searched", () => {
  const admin = mount({ projects: projects(6), allowGlobal: true });
  admin.toggle();
  assert.equal(admin.all((entry) => entry.props.role === "separator").length, 1);
  assert.equal(admin.ids().at(-1), "global");
  admin.type("global");
  assert.deepEqual(admin.ids(), ["global"]);
  assert.equal(admin.all((entry) => entry.props.role === "separator").length, 0);
  admin.unmount();

  const member = mount({ projects: projects(6) });
  member.toggle();
  assert.equal(member.all((entry) => entry.props.role === "separator").length, 0);
  member.type("global");
  assert.deepEqual(member.ids(), []);
  member.unmount();
});

test("the top bar menu opens below its button", () => {
  const css = readFileSync(new URL("../../src/styles/chat/global-workspace.css", import.meta.url), "utf8");
  assert.match(css, /\.global-workspace--rail \.global-workspace__menu \{\s*top: calc\(100% \+ [^)]+\);\s*left: 0;/);
});
