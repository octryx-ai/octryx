// Run: node --import ./tests/unit/register-ts.mjs --test tests/unit/workspaceSwitchFocus.test.mjs
//
// The Workspace switch keeps the keyboard's place: focus enters the menu or the phone's sheet, stays there while it
// is open and returns to the button or chip on Escape and after a choice.
import assert from "node:assert/strict";
import { createRequire } from "node:module";
import { after, test } from "node:test";
import { createElement } from "react";
import TestRenderer from "react-test-renderer";

import { act, load } from "./renderGuardHarness.mjs";

const reactDom = createRequire(import.meta.url)("react-dom");
const portal = reactDom.createPortal;
reactDom.createPortal = (node) => node;
after(() => { reactDom.createPortal = portal; });

function dom() {
  const target = new EventTarget();
  const body = { name: "body", style: { overflow: "" } };
  const document = { activeElement: body, body, documentElement: {}, addEventListener() {}, removeEventListener() {} };
  const element = (name, more = {}) => {
    const node = { name, isConnected: true, focus: () => { document.activeElement = node; }, getAttribute: () => null, ...more };
    return node;
  };
  const window = {
    location: { href: "https://octryx.test/chat?workspace_id=ws-b", search: "?workspace_id=ws-b" },
    history: { state: null, replaceState(_state, _title, next) { window.location = { href: next, search: new URL(next).search }; } },
    localStorage: { getItem: () => null, setItem() {} },
    addEventListener: (...args) => target.addEventListener(...args),
    removeEventListener: (...args) => target.removeEventListener(...args),
    dispatchEvent: (event) => target.dispatchEvent(event),
  };
  const press = (key, shiftKey = false) => {
    const event = Object.assign(new Event("keydown", { cancelable: true }), { key, shiftKey });
    act(() => { target.dispatchEvent(event); });
    return event;
  };
  return { document, element, window, press, focused: () => document.activeElement.name };
}

const PROJECTS = [{ id: "ws-a", name: "Alpha" }, { id: "ws-b", name: "Beta" }, { id: "ws-c", name: "Gamma" }];

function desktop() {
  const page = dom();
  const items = PROJECTS.map(({ id }) => page.element(id, { getAttribute: () => String(id === "ws-b") }));
  const button = page.element("button");
  const menu = page.element("menu", { querySelectorAll: () => items });
  const { GlobalWorkspaceSwitch } = load("chat/workspace/GlobalWorkspaceSwitch.tsx", {}, {
    window: page.window, document: page.document, CustomEvent });
  let view;
  act(() => {
    view = TestRenderer.create(createElement(GlobalWorkspaceSwitch, { projects: PROJECTS }), {
      createNodeMock: ({ type, props }) => (type === "button" ? button : props.role === "menu" ? menu : { contains: () => true }),
    });
  });
  const menus = () => view.root.findAll((node) => node.type === "div" && node.props.role === "menu");
  return {
    ...page, view, menus,
    open: () => act(() => view.root.findByProps({ "aria-haspopup": "menu" }).props.onClick()),
    menuKey: (key) => {
      let prevented = false;
      act(() => menus()[0].props.onKeyDown({ key, preventDefault: () => { prevented = true; } }));
      return prevented;
    },
    choose: (id) => act(() => view.root.findByProps({ "data-testid": `global-workspace-item-${id}` }).props.onClick()),
  };
}

test("desktop: focus enters at the current Workspace and the keys move it", () => {
  const page = desktop();
  page.open();
  assert.equal(page.focused(), "ws-b");
  for (const [key, expected] of [["ArrowDown", "ws-c"], ["ArrowDown", "ws-a"], ["ArrowUp", "ws-c"], ["Home", "ws-a"], ["End", "ws-c"]]) {
    assert.equal(page.menuKey(key), true, key);
    assert.equal(page.focused(), expected, key);
  }
  act(() => page.view.unmount());
});

test("desktop: Escape, a choice and Tab close the menu at the button", () => {
  const page = desktop();
  page.open();
  page.press("Escape");
  assert.equal(page.menus().length, 0);
  assert.equal(page.focused(), "button");

  page.open();
  page.choose("ws-c");
  assert.equal(page.menus().length, 0);
  assert.equal(page.focused(), "button");

  page.open();
  assert.equal(page.menuKey("Tab"), false, "Tab goes on from the button");
  assert.equal(page.menus().length, 0);
  assert.equal(page.focused(), "button");
  act(() => page.view.unmount());
});

function phone() {
  const page = dom();
  const items = ["close", "ws-a", "ws-b"].map((name) => page.element(name));
  const panel = page.element("panel", { querySelectorAll: () => items });
  const chip = page.element("chip");
  const { WorkspaceSwitcher } = load("mobile/WorkspaceSwitcher.tsx", {}, { window: page.window, document: page.document });
  const chosen = [];
  const element = () => createElement(WorkspaceSwitcher, { workspace: "ws-a", workspaces: PROJECTS, onChange: (id) => chosen.push(id) });
  let view;
  act(() => { view = TestRenderer.create(element(), { createNodeMock: () => panel }); });
  return {
    ...page, view, items, chosen,
    open: () => { chip.focus(); act(() => view.root.findByProps({ "data-testid": "m-workspace-chip" }).props.onClick()); },
    rerender: () => act(() => view.update(element())),
    sheets: () => view.root.findAll((node) => node.type === "div" && node.props.role === "dialog"),
    choose: (index) => act(() => view.root.findAll((node) => node.type === "button" && node.props.role === "option")[index].props.onClick()),
  };
}

test("phone: Escape and a choice return focus to the chip", () => {
  const page = phone();
  page.open();
  assert.equal(page.focused(), "panel");
  page.press("Escape");
  assert.equal(page.sheets().length, 0);
  assert.equal(page.focused(), "chip");

  page.open();
  page.choose(2);
  assert.deepEqual(page.chosen, ["ws-b"]);
  assert.equal(page.sheets().length, 0);
  assert.equal(page.focused(), "chip");
  act(() => page.view.unmount());
});

test("phone: Tab stays inside the sheet and a refresh behind it leaves focus alone", () => {
  const page = phone();
  page.open();
  page.press("Tab", true);
  assert.equal(page.focused(), "ws-b", "Shift+Tab from the sheet itself wraps to the end");
  assert.equal(page.press("Tab").defaultPrevented, true);
  assert.equal(page.focused(), "close");
  assert.equal(page.press("Tab").defaultPrevented, false, "between the ends the browser moves focus");

  page.items[1].focus();
  page.rerender();
  assert.equal(page.focused(), "ws-a");
  page.document.activeElement = page.document.body;
  page.press("Tab");
  assert.equal(page.focused(), "close", "focus that got lost comes back into the sheet");
  act(() => page.view.unmount());
});
