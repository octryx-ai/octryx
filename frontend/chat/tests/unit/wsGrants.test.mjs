// Run: node --import ./tests/unit/register-ts.mjs --test tests/unit/wsGrants.test.mjs
//
// Workspace access by keyboard: a new row stays a picker until it is saved, Remove and Save keep the focus in the
// section, and leaving for Platform access asks before it discards edits.
import assert from "node:assert/strict";
import { test } from "node:test";
import { createElement } from "react";
import TestRenderer from "react-test-renderer";
import { all } from "./adminGuardRenderers.mjs";
import { loadStubbed } from "./adminGuardStubLoader.mjs";
import { button } from "./adminGuardTreeReaders.mjs";
import { act, text, tick } from "./settingsRenderHarness.mjs";

const person = (id) => ({ id, username: id, email: `${id}@example.com`, display_name: `Person ${id}`, is_active: true, roles: [], groups: [] });
const payloadOf = (patch = {}) => ({
  available_users: ["u1", "u2"].map(person),
  available_roles: ["r1", "r2"].map((id) => ({ id, name: `Role ${id}`, description: "" })),
  available_groups: ["g1", "g2"].map((id) => ({ id, name: `Group ${id}`, description: "", is_active: true })),
  assignments: [], group_assignments: [], role_assignments: [], group_assignments_supported: true, rules: [], ...patch,
});
const direct = (...ids) => payloadOf({ assignments: ids.map((id) => ({ user_id: id, project_roles: ["member"] })) });

const host = (node) => typeof node.type === "string";
const matches = (node, selector) => selector.split(",").map((part) => part.trim())
  .some((part) => host(node) && (part.startsWith(".") ? node.props.className === part.slice(1) : node.type === part));
const ancestor = (node, selector) => {
  let at = node;
  while (at && !matches(at, selector)) at = at.parent;
  return at;
};

/** The few DOM reads and the focus call the section uses, answered from the rendered tree. */
function dom(node, focused) {
  if (!node) return null;
  return {
    closest: (selector) => dom(ancestor(node, selector), focused),
    querySelector: (selector) => dom(node.findAll((item) => item !== node && matches(item, selector))[0], focused),
    get nextElementSibling() {
      const rows = ancestor(node, "tbody").findAll((item) => item.type === "tr");
      return dom(rows[rows.indexOf(node) + 1], focused);
    },
    focus: () => focused.push(node.props["aria-label"] || text(node) || `${node.type} of ${text(ancestor(node, "tr"))}`),
  };
}

const settle = async (action) => { await act(async () => { action(); }); await tick(); };

async function open(payload, confirm = () => true) {
  const calls = [];
  const tabs = [];
  const focused = [];
  const readJson = (url, init) => new Promise((resolve, reject) => {
    calls.push({ body: init?.body ? JSON.parse(init.body) : null, resolve, reject });
  });
  const { ProjectAccessSection } = loadStubbed("admin/components/projectsTab/ProjectAccessSection.tsx", [],
    { window: { location: { search: "" }, addEventListener() {}, removeEventListener() {}, confirm } },
    { "/adminNavigation": { useAdminNavigation: () => ({ openAdminTab: (tab) => tabs.push(tab) }) } });
  let view;
  const labelled = (label) => view.root.findAll((node) => host(node) && node.props["aria-label"] === label)[0];
  await act(async () => {
    view = TestRenderer.create(
      createElement(ProjectAccessSection, { ctx: { configuringProjectQuality: { id: "w1", name: "Harbor" }, readJson } }),
      { createNodeMock: ({ type, props }) => (type === "button" && props["aria-label"]
        ? { closest: (selector) => dom(labelled(props["aria-label"]), focused).closest(selector) } : null) },
    );
  });
  await settle(() => calls[0].resolve(payload));
  return { view, calls, tabs, focused, labelled,
    press: (label) => settle(() => button(view, label).props.onClick()),
    remove: (label) => settle(() => labelled(label).props.onClick()),
    pick: (label, value) => settle(() => labelled(label).props.onChange({ target: { value } })) };
}

test("a new row stays a picker until it is saved, so the choice can still be changed", async () => {
  const ui = await open(payloadOf());
  for (const [add, label, first, second] of [["+ Add user", "Select user", "u1", "u2"],
    ["+ Add role", "Select global role", "r1", "r2"], ["+ Add group", "Select group", "g1", "g2"]]) {
    await ui.press(add);
    await ui.pick(label, first);
    assert.equal(ui.labelled(label)?.props.value, first, `${label} is still there after the first change`);
    await ui.pick(label, second);
    assert.equal(ui.labelled(label).props.value, second);
  }
  await ui.press("Save workspace access");
  const { assignments, role_assignments: roles, group_assignments: groups } = ui.calls[1].body;
  assert.deepEqual([assignments[0].user_id, roles[0].role_id, groups[0].group_id], ["u2", "r2", "g2"]);
  assert.deepEqual([assignments.length, roles.length, groups.length], [1, 1, 1]);
  await settle(() => ui.calls[1].resolve(payloadOf({
    assignments, role_assignments: roles, group_assignments: groups.map((row) => ({ ...row, is_active: true })),
  })));
  assert.equal(all(ui.view, "select").length, 0, "saved rows are fixed");
  act(() => ui.view.unmount());
});

test("Remove moves the focus to the next row, or to Add after the last one", async () => {
  const ui = await open(direct("u1", "u2"));
  await ui.remove("Remove Person u1");
  assert.match(ui.focused[0], /^input of Person u2/);
  await ui.remove("Remove Person u2");
  assert.deepEqual(ui.focused.slice(1), ["+ Add user"]);
  act(() => ui.view.unmount());
});

test("Remove before an empty new row focuses its picker, not its disabled Remove", async () => {
  const ui = await open(direct("u1"));
  await ui.press("+ Add user");
  await ui.remove("Remove Person u1");
  assert.deepEqual(ui.focused, ["Select user"]);
  assert.equal(ui.labelled("Remove user row").props.disabled, true);
  act(() => ui.view.unmount());
});

test("Save stays focusable while saving, sends once, and the rows are locked", async () => {
  const ui = await open(direct("u1"));
  await ui.press("Save workspace access");
  const saving = button(ui.view, "Saving...");
  assert.equal(saving.props.disabled, false);
  assert.equal(saving.props["aria-disabled"], true);
  assert.equal(ancestor(saving, "fieldset"), null, "a disabled fieldset would disable Save as well");
  assert.equal(all(ui.view, "fieldset").find((node) => node.props["aria-label"] === "Edit workspace access").props.disabled, true);
  await ui.press("Saving...");
  assert.equal(ui.calls.length, 2, "one read and one save");
  await settle(() => ui.calls[1].resolve(direct("u1")));
  assert.equal(button(ui.view, "Save workspace access").props["aria-disabled"], false);
  act(() => ui.view.unmount());
});

test("Open Platform access asks only when there are unsaved changes, and stays when declined", async () => {
  const asked = [];
  let answer = false;
  const ui = await open(direct("u1"), (message) => { asked.push(message); return answer; });
  await ui.press("Open Platform access");
  assert.deepEqual([asked.length, ui.tabs], [0, ["identityRoles"]]);
  await ui.remove("Remove Person u1");
  await ui.press("Open Platform access");
  assert.deepEqual([asked.length, ui.tabs.length], [1, 1]);
  answer = true;
  await ui.press("Open Platform access");
  assert.deepEqual([asked.length, ui.tabs.length], [2, 2]);
  act(() => ui.view.unmount());
});
