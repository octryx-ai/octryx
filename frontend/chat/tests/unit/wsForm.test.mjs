// Run: node --import ./tests/unit/register-ts.mjs --test tests/unit/wsForm.test.mjs
// The "Create workspace" panel uses the SDK StandardForm: validation, pending and error state, and no silent loss of
// a draft. The real SidePanel, StandardForm and ConfirmDialog are rendered.
import assert from "node:assert/strict";
import { test } from "node:test";
import { createElement, useState } from "react";
import TestRenderer from "react-test-renderer";
import { loadStubbed, stubs } from "./adminGuardStubLoader.mjs";

const { act } = TestRenderer;
globalThis.IS_REACT_ACT_ENVIRONMENT = true;

const text = (node) => (typeof node === "string" ? node : (node.children || []).map(text).join(""));

// A window or document stand-in that records its listeners.
function eventTarget(extra = {}) {
  const listeners = new Map();
  return {
    ...extra,
    addEventListener: (type, listener) => listeners.set(type, [...(listeners.get(type) ?? []), listener]),
    removeEventListener: (type, listener) => listeners.set(type, (listeners.get(type) ?? []).filter((entry) => entry !== listener)),
    emit(type, init = {}) {
      const event = { defaultPrevented: false, preventDefault() { event.defaultPrevented = true; }, ...init };
      for (const listener of [...(listeners.get(type) ?? [])]) listener(event);
      return event;
    },
  };
}

function queries(view) {
  const { root } = view;
  const byId = (id) => root.findAll((node) => typeof node.type === "string" && node.props["data-testid"] === id);
  return {
    byId,
    field: (name) => root.find((node) => typeof node.type === "string" && node.props.name === name),
    button: (label) => root.find((node) => node.type === "button" && text(node) === label),
    alerts: () => root.findAll((node) => typeof node.type === "string" && node.props.role === "alert").map(text),
    dialogs: () => root.findAll((node) => typeof node.type === "string" && node.props.role === "alertdialog"),
    type(name, value) {
      act(() => this.field(name).props.onChange({ target: { value } }));
    },
    // Like the browser: the capture phase of the ancestors runs before the form's own handler.
    async submit() {
      const event = { preventDefault() {} };
      await act(async () => {
        for (const node of root.findAll((entry) => typeof entry.type === "string" && entry.props.onSubmitCapture)) {
          node.props.onSubmitCapture(event);
        }
        root.findByType("form").props.onSubmit(event);
      });
      return event;
    },
  };
}

function mountDrawer(props = {}, initial = {}) {
  const window = eventTarget();
  const document = eventTarget({ activeElement: null });
  const { WorkspaceCreateDrawer } = loadStubbed("admin/components/projectsTab/WorkspaceCreateDrawer.tsx", [], { window, document });
  const seen = { submits: [], closes: 0, draft: null };
  function Host(hostProps) {
    const [name, setName] = useState(initial.name ?? "");
    const [description, setDescription] = useState(initial.description ?? "");
    seen.draft = { name, description };
    return createElement(WorkspaceCreateDrawer, {
      name, description, setName, setDescription, error: null, creating: false,
      onSubmit: (event) => { seen.submits.push(event); },
      onClose: () => { seen.closes += 1; },
      ...hostProps,
    });
  }
  let view;
  act(() => { view = TestRenderer.create(createElement(Host, props)); });
  return {
    ...queries(view), window, document, seen,
    update: (next) => act(() => view.update(createElement(Host, next))),
    unmount: () => act(() => view.unmount()),
  };
}

test("the form has exactly the fields the server accepts, labelled, and edits the parent's draft", () => {
  const drawer = mountDrawer();
  assert.equal(drawer.field("name").props["aria-required"], true);
  assert.equal(drawer.field("description").type, "textarea");
  assert.equal(drawer.field("description").props["aria-required"], false);
  drawer.type("name", "Example team");
  drawer.type("description", "Shared work");
  assert.deepEqual(drawer.seen.draft, { name: "Example team", description: "Shared work" });
  drawer.unmount();
});

test("a blank name is explained at the field and never submitted", async () => {
  const drawer = mountDrawer({}, { name: "   " });
  await drawer.submit();
  assert.equal(drawer.seen.submits.length, 0);
  const name = drawer.field("name");
  assert.equal(name.props["aria-invalid"], true);
  assert.match(text(drawer.byId("workspace-create-panel")[0]), /Name is required\./);
  drawer.unmount();
});

test("a valid submit passes the form event on to the parent's handler", async () => {
  const drawer = mountDrawer({}, { name: "Example team" });
  const event = await drawer.submit();
  assert.equal(drawer.seen.submits.length, 1);
  assert.equal(drawer.seen.submits[0], event);
  drawer.unmount();
});

test("while creating, edits, a second submit and every way to close are blocked", async () => {
  const drawer = mountDrawer({ creating: true }, { name: "Example team" });
  assert.equal(drawer.field("name").props.readOnly, true);
  drawer.type("name", "Changed");
  await drawer.submit();
  act(() => drawer.byId("workspace-create-panel-close")[0].props.onClick());
  act(() => { drawer.document.emit("keydown", { key: "Escape" }); });
  assert.equal(drawer.seen.draft.name, "Example team");
  assert.equal(drawer.seen.submits.length, 0);
  assert.equal(drawer.seen.closes, 0);
  assert.equal(drawer.dialogs().length, 0);
  drawer.unmount();
});

test("a server error is shown as an alert, keeps the draft and allows a retry", async () => {
  const drawer = mountDrawer({}, { name: "Example team" });
  drawer.update({ error: "A workspace with this name exists." });
  assert.deepEqual(drawer.alerts(), ["A workspace with this name exists."]);
  assert.equal(drawer.field("name").props.value, "Example team");
  await drawer.submit();
  assert.equal(drawer.seen.submits.length, 1);
  drawer.unmount();
});

test("an untouched form closes at once", () => {
  const drawer = mountDrawer();
  act(() => drawer.button("Cancel").props.onClick());
  assert.equal(drawer.seen.closes, 1);
  assert.equal(drawer.dialogs().length, 0);
  drawer.unmount();
});

test("Cancel, the close button, the backdrop and Escape ask before a draft is discarded", () => {
  const backdrop = {};
  const ways = {
    cancel: (drawer) => drawer.button("Cancel").props.onClick(),
    close: (drawer) => drawer.byId("workspace-create-panel-close")[0].props.onClick(),
    backdrop: (drawer) => drawer.byId("workspace-create-panel-backdrop")[0].props.onMouseDown({ target: backdrop, currentTarget: backdrop }),
    escape: (drawer) => { drawer.document.emit("keydown", { key: "Escape" }); },
  };
  for (const [way, close] of Object.entries(ways)) {
    const drawer = mountDrawer({}, { description: "Only a description" });
    act(() => close(drawer));
    assert.equal(drawer.seen.closes, 0, way);
    assert.equal(drawer.dialogs().length, 1, way);
    drawer.unmount();
  }
});

test("keeping the draft returns to the form; discarding clears it and closes", () => {
  const drawer = mountDrawer({}, { name: "Example team", description: "Shared work" });
  const dialogButton = (label) => drawer.dialogs()[0].find((node) => node.type === "button" && text(node) === label);
  act(() => drawer.button("Cancel").props.onClick());
  act(() => dialogButton("Cancel").props.onClick());
  assert.equal(drawer.dialogs().length, 0);
  assert.equal(drawer.seen.closes, 0);
  assert.deepEqual(drawer.seen.draft, { name: "Example team", description: "Shared work" });

  act(() => drawer.button("Cancel").props.onClick());
  act(() => dialogButton("Discard draft").props.onClick());
  assert.equal(drawer.seen.closes, 1);
  assert.deepEqual(drawer.seen.draft, { name: "", description: "" });
  drawer.unmount();
});

test("leaving the page asks only while there is a draft", () => {
  const drawer = mountDrawer();
  assert.equal(drawer.window.emit("beforeunload").defaultPrevented, false);
  drawer.type("name", "Example team");
  assert.equal(drawer.window.emit("beforeunload").defaultPrevented, true);
  drawer.unmount();
  assert.equal(drawer.window.emit("beforeunload").defaultPrevented, false);
});

test("in the Workspaces tab, a refused create keeps the draft and a retry sends the same server request", async () => {
  const { AdminProjectsTab } = loadStubbed(
    "admin/components/AdminProjectsTab.tsx",
    ["/AdminProjectsSummarySection", "/WorkspaceSettingsPage", "/WorkspaceSidePanel"],
    { window: eventTarget({ location: { search: "" } }), document: eventTarget({ activeElement: null }) },
    {
      "/workspaceSettingsLink": { pendingWorkspaceSettings: () => null, requestWorkspaceSettings() {}, takeUrlWorkspaceSection() {} },
      "/useWorkspaceProblemCounts": { useWorkspaceProblemCounts: () => null },
      "/useWorkspaceClasses": { useWorkspaceClasses: () => null },
    },
  );
  const posts = [];
  const ctx = {
    adminProjects: [],
    setAdminProjects() {},
    readJson: async (url, init) => {
      if (init?.method !== "POST") return [];
      posts.push({ url, body: JSON.parse(init.body) });
      if (posts.length === 1) throw new Error("You may not create workspaces.");
      return { id: "p-new" };
    },
  };
  let view;
  act(() => { view = TestRenderer.create(createElement(AdminProjectsTab, { ctx })); });
  const tab = queries(view);
  act(() => stubs(view, "AdminProjectsSummarySection")[0].props.onCreateWorkspace());
  tab.type("name", "  Example team ");
  await tab.submit();
  assert.deepEqual(tab.alerts(), ["You may not create workspaces."]);
  assert.equal(tab.field("name").props.value, "  Example team ");
  await tab.submit();
  const request = { url: "/api/v1/projects", body: { name: "Example team", description: null, config: {} } };
  assert.deepEqual(posts, [request, request]);
  assert.equal(tab.byId("workspace-create-panel").length, 0);
  assert.equal(tab.byId("workspace-created").length, 1);
  act(() => view.unmount());
});
