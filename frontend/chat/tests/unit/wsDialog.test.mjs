// Run: node --import ./tests/unit/register-ts.mjs --test tests/unit/wsDialog.test.mjs
// "Discard this draft?" in the "Create workspace" panel is modal: Tab stays in it and the form behind it is inert.
// The real SidePanel, StandardForm and ConfirmDialog are rendered.
import assert from "node:assert/strict";
import { test } from "node:test";
import { createElement } from "react";
import TestRenderer from "react-test-renderer";
import { loadStubbed } from "./adminGuardStubLoader.mjs";

const { act } = TestRenderer;
globalThis.IS_REACT_ACT_ENVIRONMENT = true;

const text = (node) => (typeof node === "string" ? node : (node.children || []).map(text).join(""));

function eventTarget(extra = {}) {
  const listeners = new Map();
  return {
    ...extra,
    addEventListener: (type, listener) => listeners.set(type, [...(listeners.get(type) ?? []), listener]),
    removeEventListener: (type, listener) => listeners.set(type, (listeners.get(type) ?? []).filter((entry) => entry !== listener)),
    emit(type, init = {}) {
      const event = {
        defaultPrevented: false, stopped: false,
        preventDefault() { event.defaultPrevented = true; },
        stopPropagation() { event.stopped = true; },
        ...init,
      };
      for (const listener of [...(listeners.get(type) ?? [])]) listener(event);
      return event;
    },
  };
}

function mountDrawer() {
  const document = eventTarget({ activeElement: null });
  const focusable = (label) => {
    const node = { label, focus() { document.activeElement = node; } };
    return node;
  };
  const cancel = focusable("Cancel");
  const discard = focusable("Discard draft");
  const { WorkspaceCreateDrawer } = loadStubbed(
    "admin/components/projectsTab/WorkspaceCreateDrawer.tsx", [], { window: eventTarget(), document },
  );
  const seen = { closes: 0 };
  const props = {
    name: "Example team", description: "", error: null, creating: false,
    setName() {}, setDescription() {}, onSubmit() {}, onClose() { seen.closes += 1; },
  };
  const createNodeMock = (element) => (element.props["data-testid"] === "workspace-discard-confirm"
    ? { querySelectorAll: () => [cancel, discard] }
    : { focus() {}, querySelector: () => null, querySelectorAll: () => [] });
  let view;
  act(() => { view = TestRenderer.create(createElement(WorkspaceCreateDrawer, props), { createNodeMock }); });
  const { root } = view;
  const dialogs = () => root.findAll((node) => typeof node.type === "string" && node.props.role === "alertdialog");
  const formArea = () => root.find((node) => typeof node.type === "string" && Boolean(node.props.onSubmitCapture));
  const panelClose = () => root.find((node) => node.type === "button" && node.props["data-testid"] === "workspace-create-panel-close");
  return {
    document, seen, cancel, discard, dialogs, formArea,
    inert: () => formArea().props.inert === "",
    requestClose: () => act(() => panelClose().props.onClick()),
    press: (label) => act(() => dialogs()[0].find((node) => node.type === "button" && text(node) === label).props.onClick()),
    key(init) {
      let event;
      act(() => { event = document.emit("keydown", init); });
      return event;
    },
    unmount: () => act(() => view.unmount()),
  };
}

test("the form is inert only while the confirmation is open, and the confirmation is outside it", () => {
  const drawer = mountDrawer();
  assert.equal(drawer.inert(), false);
  drawer.requestClose();
  assert.equal(drawer.dialogs().length, 1);
  assert.equal(drawer.inert(), true);
  assert.equal(drawer.formArea().findAll((node) => node.props.role === "alertdialog").length, 0);
  drawer.press("Cancel");
  assert.equal(drawer.dialogs().length, 0);
  assert.equal(drawer.inert(), false);
  drawer.unmount();
});

test("Tab and Shift+Tab cycle inside the confirmation and never reach the panel's own trap", () => {
  const drawer = mountDrawer();
  drawer.requestClose();
  const steps = [
    [false, drawer.cancel], [false, drawer.discard], [false, drawer.cancel],
    [true, drawer.discard], [true, drawer.cancel],
  ];
  for (const [shiftKey, expected] of steps) {
    const event = drawer.key({ key: "Tab", shiftKey });
    assert.equal(drawer.document.activeElement, expected);
    assert.equal(event.defaultPrevented, true);
    assert.equal(event.stopped, true);
  }
  // Focus that got behind the confirmation is brought back.
  drawer.document.activeElement = { label: "behind" };
  drawer.key({ key: "Tab", shiftKey: true });
  assert.equal(drawer.document.activeElement, drawer.discard);
  drawer.unmount();
});

test("Tab is left to the panel before and after the confirmation", () => {
  const drawer = mountDrawer();
  assert.equal(drawer.key({ key: "Tab", shiftKey: false }).defaultPrevented, false);
  drawer.requestClose();
  drawer.press("Cancel");
  assert.equal(drawer.key({ key: "Tab", shiftKey: false }).defaultPrevented, false);
  drawer.unmount();
});

test("keeping the draft returns focus once the form is no longer inert", () => {
  const drawer = mountDrawer();
  const inertAtFocus = [];
  drawer.document.activeElement = { focus() { inertAtFocus.push(drawer.inert()); } };
  drawer.requestClose();
  assert.deepEqual(inertAtFocus, []);
  // A second close request behind the confirmation must not replace the remembered field.
  drawer.document.activeElement = drawer.cancel;
  drawer.requestClose();
  drawer.press("Cancel");
  assert.deepEqual(inertAtFocus, [false]);
  assert.equal(drawer.seen.closes, 0);
  drawer.unmount();
});
