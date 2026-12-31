// Run: node --import ./tests/unit/register-ts.mjs --test tests/unit/foundryForm.test.mjs
import assert from "node:assert/strict";
import { test } from "node:test";
import { createElement, useState } from "react";
import TestRenderer from "react-test-renderer";
import { StandardForm, validateForm } from "../../src/foundry/StandardForm.ts";

const { act } = TestRenderer;
globalThis.IS_REACT_ACT_ENVIRONMENT = true;

const spec = {
  title: "Edit item",
  submitLabel: "Save",
  fields: [
    { kind: "text", id: "name", label: "Name", required: true, help: "Shown in lists.", maxLength: 10 },
    { kind: "checkbox", id: "enabled", label: "Enabled" },
    {
      kind: "select", id: "size", label: "Size", required: true,
      options: [{ value: "s", label: "Small" }, { value: "l", label: "Large" }],
    },
  ],
};
const valid = { name: "Alpha", enabled: false, size: "s" };

const text = (node) => (typeof node === "string" ? node : (node.children || []).map(text).join(""));
const event = () => ({ preventDefault() {} });

function mount(props = {}, initial = valid) {
  const focused = [];
  const changes = [];
  const body = {};
  const doc = { body, activeElement: body };
  // Like a browser, a disabled control ignores focus().
  const createNodeMock = ({ props: nodeProps }) => {
    const node = {
      ownerDocument: doc,
      focus() {
        if (nodeProps.disabled) return;
        focused.push(nodeProps.name ?? nodeProps.role);
        doc.activeElement = node;
      },
    };
    return node;
  };
  function Host(hostProps) {
    const [values, setValues] = useState(initial);
    return createElement(StandardForm, {
      spec, values, onSubmit() {},
      onChange: (next) => { changes.push(next); setValues(next); },
      ...hostProps,
    });
  }
  let renderer;
  act(() => {
    renderer = TestRenderer.create(createElement(Host, props), { createNodeMock });
  });
  const { root } = renderer;
  return {
    root, focused, changes, doc,
    field: (name) => root.find((n) => typeof n.type === "string" && n.props.name === name),
    button: (label) => root.find((n) => n.type === "button" && text(n) === label),
    alerts: () => root.findAll((n) => n.props.role === "alert").map(text),
    submit: () => act(async () => { root.findByType("form").props.onSubmit(event()); }),
    update: (next) => act(() => renderer.update(createElement(Host, next))),
  };
}

test("fields are controlled and labelled, with help text associated", () => {
  const form = mount();
  const name = form.field("name");
  assert.equal(name.props.value, "Alpha");
  assert.equal(name.props.type, "text");
  const label = form.root.find((n) => n.type === "label" && n.props.htmlFor === name.props.id);
  assert.match(text(label), /Name/);
  assert.equal(text(form.root.findByProps({ id: name.props["aria-describedby"] })), "Shown in lists.");

  act(() => name.props.onChange({ target: { value: "Beta" } }));
  act(() => form.field("enabled").props.onChange({ target: { checked: true } }));
  act(() => form.field("size").props.onChange({ target: { value: "l" } }));
  assert.deepEqual(form.changes.at(-1), { name: "Beta", enabled: true, size: "l" });
});

test("invalid submit shows linked errors, focuses the first one and does not submit", async () => {
  let calls = 0;
  const form = mount({ onSubmit: () => { calls += 1; } }, { name: "  " });
  assert.equal(form.field("name").props["aria-invalid"], false);
  await form.submit();
  assert.equal(calls, 0);
  assert.deepEqual(form.focused, ["name"]);
  for (const id of ["name", "size"]) {
    const control = form.field(id);
    assert.equal(control.props["aria-invalid"], true);
    const errorId = control.props["aria-describedby"].split(" ").at(-1);
    assert.match(text(form.root.findByProps({ id: errorId })), /required/);
  }
  act(() => form.field("name").props.onChange({ target: { value: "Fixed" } }));
  assert.equal(form.field("name").props["aria-invalid"], false);
});

test("validateForm covers length, required checkbox, stale option and custom rules", () => {
  assert.deepEqual(validateForm(spec, valid), {});
  assert.match(validateForm(spec, { ...valid, name: "x".repeat(11) }).name, /10/);
  assert.match(validateForm(spec, { ...valid, size: "gone" }).size, /available/);
  const custom = {
    ...spec,
    fields: [
      { kind: "checkbox", id: "agree", label: "Agree", required: true },
      { kind: "text", id: "code", label: "Code", validate: (value) => (value === "ok" ? undefined : "Use ok.") },
    ],
  };
  assert.deepEqual(Object.keys(validateForm(custom, {})), ["agree", "code"]);
  assert.deepEqual(validateForm(custom, { agree: true, code: "ok" }), {});
});

test("a stale select value stays visible instead of showing another option", () => {
  const form = mount({}, { ...valid, size: "gone" });
  const size = form.field("size");
  assert.equal(size.props.value, "gone");
  const stale = size.findAllByType("option").find((option) => option.props.value === "gone");
  assert.equal(stale.props.disabled, true);
});

test("repeated submit events call onSubmit once until it settles", async () => {
  const calls = [];
  let finish;
  const form = mount({
    onSubmit: (values) => { calls.push(values); return new Promise((resolve) => { finish = resolve; }); },
  });
  await act(async () => {
    const { onSubmit } = form.root.findByType("form").props;
    onSubmit(event());
    onSubmit(event());
  });
  await form.submit();
  assert.deepEqual(calls, [valid]);
  assert.equal(form.root.findByType("form").props["aria-busy"], true);
  await act(async () => finish());
  assert.equal(form.root.findByType("form").props["aria-busy"], false);
  await form.submit();
  assert.equal(calls.length, 2);
});

test("a rejected submit keeps the draft, hides raw details and allows retry", async () => {
  let calls = 0;
  const form = mount({ onSubmit: async () => { calls += 1; throw new Error("raw detail"); } });
  act(() => form.field("name").props.onChange({ target: { value: "Draft" } }));
  await form.submit();
  assert.equal(form.field("name").props.value, "Draft");
  assert.equal(form.alerts().length, 1);
  assert.doesNotMatch(form.alerts()[0], /raw detail/);
  await form.submit();
  assert.equal(calls, 2);
});

test("server errors render as text, keep the draft and do not block resubmission", async () => {
  let calls = 0;
  const onSubmit = () => { calls += 1; };
  const form = mount({ onSubmit });
  act(() => form.field("name").props.onChange({ target: { value: "Draft" } }));
  form.update({
    onSubmit, error: "<b>Conflict</b>",
    fieldErrors: { name: "Name is taken.", other: "Quota reached." },
  });
  assert.equal(form.field("name").props.value, "Draft");
  assert.equal(form.field("name").props["aria-invalid"], true);
  assert.match(text(form.root), /Name is taken\./);
  assert.match(form.alerts()[0], /<b>Conflict<\/b>/);
  assert.match(form.alerts()[0], /Quota reached\./, "errors for unknown fields are not dropped");
  await form.submit();
  assert.equal(calls, 1);
});

test("pending blocks edits, submit and cancel but keeps every control focusable", async () => {
  let calls = 0;
  const count = () => { calls += 1; };
  const form = mount({ pending: true, onSubmit: count, onCancel: count });
  assert.equal(form.field("name").props.readOnly, true);
  for (const control of [
    form.field("name"), form.field("enabled"), form.field("size"),
    form.button("Cancel"), form.button("Working…"),
  ]) {
    assert.ok(!control.props.disabled);
  }
  for (const control of [
    form.field("enabled"), form.field("size"), form.button("Cancel"), form.button("Working…"),
  ]) {
    assert.equal(control.props["aria-disabled"], true);
  }
  act(() => form.field("name").props.onChange({ target: { value: "Beta" } }));
  act(() => form.field("enabled").props.onChange({ target: { checked: true } }));
  act(() => form.field("size").props.onChange({ target: { value: "l" } }));
  act(() => form.button("Cancel").props.onClick());
  await form.submit();
  assert.equal(calls, 0);
  assert.deepEqual(form.changes, []);

  form.update({ onSubmit: count, onCancel: count });
  assert.equal(form.field("name").props.readOnly, false);
  assert.equal(form.button("Save").props["aria-disabled"], undefined);
  act(() => form.field("name").props.onChange({ target: { value: "Beta" } }));
  assert.equal(form.changes.at(-1).name, "Beta");
});

test("edits and cancel in the same tick as a submit are ignored", async () => {
  let cancels = 0;
  let finish;
  const form = mount({
    onSubmit: () => new Promise((resolve) => { finish = resolve; }),
    onCancel: () => { cancels += 1; },
  });
  await act(async () => {
    const name = form.field("name");
    const cancel = form.button("Cancel");
    form.root.findByType("form").props.onSubmit(event());
    name.props.onChange({ target: { value: "Late" } });
    cancel.props.onClick();
  });
  assert.deepEqual(form.changes, []);
  assert.equal(cancels, 0);
  await act(async () => finish());
});

test("a rejected submit focuses the error summary, again on each retry", async () => {
  const form = mount({ onSubmit: async () => { throw new Error("raw detail"); } });
  await form.submit();
  assert.deepEqual(form.focused, ["alert"]);
  assert.equal(form.root.findByProps({ role: "alert" }).props.tabIndex, -1);
  await form.submit();
  assert.deepEqual(form.focused, ["alert", "alert"]);
});

test("server field errors focus the first invalid field once the request settles", async () => {
  const onSubmit = () => {};
  const form = mount({ onSubmit });
  await form.submit();
  form.update({ onSubmit, pending: true });
  const errors = { size: "Not available.", name: "Name is taken." };
  form.update({ onSubmit, pending: true, error: "Conflict", fieldErrors: errors });
  assert.deepEqual(form.focused, [], "focus waits until the form is editable");
  form.update({ onSubmit, error: "Conflict", fieldErrors: errors });
  assert.deepEqual(form.focused, ["name"], "form order decides, not error order");
  form.update({ onSubmit, error: "Conflict again", fieldErrors: { size: "Not available." } });
  assert.deepEqual(form.focused, ["name"], "one submit moves focus at most once");
});

test("a failure does not steal focus when the user moved elsewhere", async () => {
  let fail;
  const form = mount({ onSubmit: () => new Promise((_, reject) => { fail = reject; }) });
  form.doc.activeElement = { id: "submit" };
  await form.submit();
  const elsewhere = { id: "elsewhere" };
  form.doc.activeElement = elsewhere;
  await act(async () => fail(new Error("raw detail")));
  assert.equal(form.alerts().length, 1);
  assert.deepEqual(form.focused, []);
  assert.equal(form.doc.activeElement, elsewhere);
});

test("errors without a submit, or after further edits, do not move focus", async () => {
  const onSubmit = () => {};
  const form = mount({ onSubmit });
  form.update({ onSubmit, fieldErrors: { name: "Name is taken." } });
  form.update({ onSubmit });
  await form.submit();
  act(() => form.field("name").props.onChange({ target: { value: "Beta" } }));
  form.update({ onSubmit, fieldErrors: { name: "Name is taken." } });
  assert.deepEqual(form.focused, []);
});

test("a failure focuses the summary when the fields became unavailable", async () => {
  const onSubmit = () => {};
  const form = mount({ onSubmit });
  await form.submit();
  form.update({
    onSubmit, disabledReason: "Access was removed.", error: "Forbidden", fieldErrors: { name: "Locked." },
  });
  assert.deepEqual(form.focused, ["alert"]);
});

test("disabled capability explains itself, blocks submit and still allows cancel", async () => {
  let submits = 0;
  let cancels = 0;
  const form = mount({
    disabledReason: "You have read-only access.",
    onSubmit: () => { submits += 1; }, onCancel: () => { cancels += 1; },
  });
  assert.match(text(form.root), /You have read-only access\./);
  assert.equal(form.field("size").props.disabled, true);
  assert.equal(form.button("Save").props.disabled, true);
  await form.submit();
  assert.equal(submits, 0);
  assert.ok(!form.button("Cancel").props.disabled);
  assert.equal(form.button("Cancel").props["aria-disabled"], undefined);
  act(() => form.button("Cancel").props.onClick());
  assert.equal(cancels, 1);
});
