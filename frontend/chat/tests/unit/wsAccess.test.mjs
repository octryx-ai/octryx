// Workspace access: answers of a workspace the page has left never show or save in the next one, refusals name their
// workspace and drop what may no longer be shown, and direct and inherited grants are told apart.
import assert from "node:assert/strict";
import { test } from "node:test";
import { createElement } from "react";
import { load } from "./adminPartsLoader.mjs";
import { act, text, tick } from "./settingsRenderHarness.mjs";
import { all, buttons, createAsync, includesAll, plain } from "./adminGuardRenderers.mjs";
import { button } from "./adminGuardTreeReaders.mjs";

const person = (id, patch = {}) => ({ id, username: id, email: `${id}@example.com`, display_name: `Person ${id}`, is_active: true,
  roles: [], groups: [], ...patch });
const payloadOf = (users, patch = {}) => ({ available_users: users, available_roles: [], available_groups: [], assignments: [],
  group_assignments: [], role_assignments: [], group_assignments_supported: true, rules: [], ...patch });
const direct = (id, roles = ["member"]) => payloadOf([person(id)], { assignments: [{ user_id: id, project_roles: roles }] });
const refusal = (status, message) => Object.assign(new Error(message), { status });

/** A readJson whose answers the test settles by hand, in any order. */
function manualServer() {
  const calls = [];
  const readJson = (url, init) => new Promise((resolve, reject) => {
    calls.push({ url, headers: init?.headers, method: init?.method || "GET", body: init?.body ? JSON.parse(init.body) : null, resolve, reject });
  });
  return { calls, readJson };
}
const settle = async (action) => { await act(async () => { action(); }); await tick(); };
const press = (view, label) => settle(() => button(view, label).props.onClick());
const alerts = (view) => view.root.findAll((node) => typeof node.type === "string" && node.props.role === "alert").map(text);
const saveButton = (view) => button(view, "Save workspace access");
const editorLocked = (view) => all(view, "fieldset").find((node) => node.props.className === "project-access__editor").props.disabled;

const { ProjectAccessSection } = load("admin/components/projectsTab/ProjectAccessSection.tsx");
const section = (id, readJson) => createElement(ProjectAccessSection, { ctx: { configuringProjectQuality: { id, name: `Workspace ${id}` }, readJson } });
const show = (view, id, readJson) => settle(() => view.update(section(id, readJson)));

test("switching the workspace removes the old rows and Save at once", async () => {
  const { calls, readJson } = manualServer();
  const view = await createAsync(section("a", readJson));
  await settle(() => calls[0].resolve(direct("u1")));
  assert.ok(text(view.root).includes("Person u1"));
  await show(view, "b", readJson);
  assert.ok(!text(view.root).includes("Person u1"));
  assert.equal(saveButton(view), undefined);
  assert.ok(!text(view.root).includes("0 users"), "no counts before the answer");
  await settle(() => calls[1].resolve(direct("u2")));
  await press(view, "Save workspace access");
  assert.match(calls[2].url, /projects\/b\/access$/);
  assert.deepEqual(calls[2].body.assignments, [{ user_id: "u2", project_roles: ["member"] }]);
  act(() => view.unmount());
});

test("a late read or refusal of the old workspace changes nothing in the new one", async () => {
  for (const late of [(call) => call.resolve(direct("u1")), (call) => call.reject(refusal(403, "Forbidden"))]) {
    const { calls, readJson } = manualServer();
    const view = await createAsync(section("a", readJson));
    await show(view, "b", readJson);
    await settle(() => calls[1].resolve(direct("u2")));
    await settle(() => late(calls[0]));
    assert.ok(text(view.root).includes("Person u2"));
    assert.ok(!text(view.root).includes("Person u1"));
    assert.deepEqual(alerts(view), []);
    act(() => view.unmount());
  }
});

test("a late save answer of the old workspace changes nothing in the new one", async () => {
  for (const late of [(call) => call.resolve(direct("u1")), (call) => call.reject(refusal(403, "Forbidden"))]) {
    const { calls, readJson } = manualServer();
    const view = await createAsync(section("a", readJson));
    await settle(() => calls[0].resolve(direct("u1")));
    await press(view, "Save workspace access");
    await show(view, "b", readJson);
    await settle(() => calls[2].resolve(direct("u2")));
    assert.equal(saveButton(view).props.disabled, false);
    await settle(() => late(calls[1]));
    assert.ok(text(view.root).includes("Person u2"));
    assert.ok(!text(view.root).includes("Person u1"));
    assert.deepEqual(alerts(view), []);
    act(() => view.unmount());
  }
});

test("a refused read names the workspace and removes the access data; a failed one keeps it", async () => {
  const { calls, readJson } = manualServer();
  const view = await createAsync(section("a", readJson));
  await settle(() => calls[0].resolve(direct("u1")));
  await press(view, "Refresh");
  assert.equal(editorLocked(view), true, "no edits while an answer would replace them");
  await settle(() => calls[1].reject(refusal(503, "Busy")));
  assert.deepEqual(alerts(view), ["Access for Workspace a could not be loaded: Busy"]);
  assert.ok(text(view.root).includes("Person u1"));
  await press(view, "Refresh");
  await settle(() => calls[2].reject(refusal(403, "Forbidden")));
  assert.deepEqual(alerts(view), ["Access for Workspace a could not be loaded: Forbidden"]);
  assert.ok(!text(view.root).includes("Person u1"));
  assert.equal(saveButton(view), undefined);
  act(() => view.unmount());
});

test("a refused save keeps the edits, an unanswered one is not called unsaved, a stored one is confirmed", async () => {
  const { calls, readJson } = manualServer();
  const view = await createAsync(section("a", readJson));
  await settle(() => calls[0].resolve(direct("u1")));
  const owner = () => all(view, "input").find((node) => node.props.type === "checkbox");
  await settle(() => owner().props.onChange({ target: { checked: true } }));
  assert.ok(text(view.root).includes("Unsaved changes."));
  assert.ok(buttons(view).includes("Discard changes and refresh"));
  await press(view, "Save workspace access");
  assert.equal(editorLocked(view), true);
  await settle(() => calls[1].reject(refusal(403, "Forbidden")));
  assert.deepEqual(alerts(view), ["Access for Workspace a was not saved: Forbidden"]);
  assert.equal(owner().props.checked, true);
  await press(view, "Save workspace access");
  await settle(() => calls[2].reject(new Error("Network down")));
  assert.match(alerts(view)[0], /^It is not known whether access for Workspace a was saved\. .*\(Network down\)$/);
  await press(view, "Save workspace access");
  await settle(() => calls[3].resolve(direct("u1", ["member", "owner"])));
  assert.deepEqual(alerts(view), []);
  includesAll(text(view.root), ["Workspace access saved."]);
  assert.ok(!text(view.root).includes("Unsaved changes."));
  act(() => view.unmount());
});

test("a row without any workspace role cannot be saved as a member by accident", async () => {
  const { calls, readJson } = manualServer();
  const view = await createAsync(section("a", readJson));
  await settle(() => calls[0].resolve(direct("u1", ["viewer"])));
  await settle(() => all(view, "input").filter((node) => node.props.type === "checkbox")[2].props.onChange({ target: { checked: false } }));
  assert.equal(saveButton(view).props.disabled, true);
  includesAll(text(view.root), ["Choose at least one workspace role in every row, or remove the row."]);
  act(() => view.unmount());
});

test("the saved grants tell direct from inherited roles and leave out inactive groups", () => {
  const { personAccessRows } = load("admin/components/projectsTab/projectAccessGrants.ts");
  const payload = payloadOf([
    person("u1", { roles: ["operator"], groups: ["Ops", "Old"] }), person("u2", { groups: ["Old"] }), person("u3", { roles: ["operator"] }),
  ], {
    assignments: [{ user_id: "u1", project_roles: ["owner"] }],
    available_roles: [{ id: "r1", name: "operator", description: "" }],
    role_assignments: [{ role_id: "r1", role: "operator", project_roles: ["viewer"] }],
    available_groups: [{ id: "g1", name: "Ops", description: "", is_active: true }, { id: "g2", name: "Old", description: "", is_active: false }],
    group_assignments: [{ group_id: "g1", name: "Ops", is_active: true, project_roles: ["member"] },
      { group_id: "g2", name: "Old", is_active: false, project_roles: ["owner"] }],
  });
  const rows = (value) => plain(personAccessRows(value).map((row) => [row.user.id, row.direct, row.inherited]));
  assert.deepEqual(rows(payload), [
    ["u1", ["owner"], ["viewer via global role operator", "member via group Ops"]],
    ["u3", [], ["viewer via global role operator"]],
  ]);
  assert.deepEqual(rows({ ...payload, group_assignments_supported: false })[0][2], ["viewer via global role operator"]);
});

test("a granted user, role or group the pickers no longer offer keeps its name", async () => {
  const { calls, readJson } = manualServer();
  const view = await createAsync(section("a", readJson));
  await settle(() => calls[0].resolve(payloadOf([], {
    assignments: [{ user_id: "u9", username: "gone", email: "gone@example.com", display_name: "Former user", is_active: false, project_roles: ["member"] }],
    role_assignments: [{ role_id: "r9", role: "former-role", project_roles: ["viewer"] }],
    group_assignments: [{ group_id: "g9", name: "Former group", description: "", is_active: false, project_roles: ["member"] }],
  })));
  includesAll(text(view.root), ["Former user", "former-role", "Former group"]);
  assert.equal(all(view, "select").length, 0);
  act(() => view.unmount());
});

test("saving sends the version that was displayed and a conflict keeps the edits", async () => {
  const { calls, readJson } = manualServer();
  const view = await createAsync(section("a", readJson));
  await settle(() => calls[0].resolve({ ...direct("u1"), revision: "v1" }));
  const owner = () => all(view, "input").find((node) => node.props.type === "checkbox");
  await settle(() => owner().props.onChange({ target: { checked: true } }));
  await press(view, "Save workspace access");
  assert.equal(calls[1].headers["If-Match"], '"v1"');
  await settle(() => calls[1].reject(refusal(412, "Workspace access changed.")));
  assert.match(alerts(view)[0], /Workspace access changed/);
  assert.equal(owner().props.checked, true);
  act(() => view.unmount());
});
