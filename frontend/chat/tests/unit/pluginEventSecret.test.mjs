// A plugin's events for flows: the detail panel lists what it may push and where to, and a Workspace admin
// issues the event secret, shown once; a reader sees no button.
import assert from "node:assert/strict";
import { test } from "node:test";
import { createElement } from "react";
import { act, text } from "./settingsRenderHarness.mjs";
import { createAsync } from "./adminGuardRenderers.mjs";
import { loadStubbed } from "./adminGuardStubLoader.mjs";
import { button } from "./adminGuardTreeReaders.mjs";

const install = { id: "inst 1", plugin: "acme.mail", workspace_id: "w1",
  triggers: [{ type: "mail.received", title: "A mail arrives", subject_kind: "mail", fields: [] }] };

function load(issueEventSecret, confirm = () => true) {
  return loadStubbed("admin/components/plugins/PluginEventSecret.tsx", [], { window: { confirm } }, { "./pluginsApi": {
    issueEventSecret, pluginEventsPath: (id) => `/api/v1/plugin-events/${encodeURIComponent(id)}` } }).PluginEventSecret;
}

test("an admin issues the event secret once and sees where the plugin sends its events", async () => {
  const issued = [];
  const PluginEventSecret = load(async (id) => { issued.push(id); return { install_id: id, event_secret: "s3cr3t-value" }; });
  const view = await createAsync(createElement(PluginEventSecret, { install, canEdit: true }));
  const shown = text(view.root);
  assert.ok(shown.includes("A mail arrives") && shown.includes("plugin:acme.mail:mail.received"));
  assert.ok(shown.includes("/api/v1/plugin-events/inst%201") && !shown.includes("s3cr3t-value"));
  await act(async () => button(view, "Issue an event secret").props.onClick());
  assert.deepEqual(issued, ["inst 1"]);
  assert.ok(text(view.root).includes("s3cr3t-value"));
  assert.ok(button(view, "Replace the event secret"));
});

test("a reader of the panel gets no secret button", async () => {
  const PluginEventSecret = load(async () => { throw new Error("not called"); });
  const view = await createAsync(createElement(PluginEventSecret, { install, canEdit: false }));
  assert.equal(view.root.findAll((node) => node.type === "button").length, 0);
});

test("replacing a set secret asks first and keeps it when declined", async () => {
  const issued = [];
  let answer = false;
  const PluginEventSecret = load(async (id) => { issued.push(id); return { install_id: id, event_secret: "next" }; },
    () => answer);
  const view = await createAsync(createElement(PluginEventSecret, { install: { ...install, event_secret_set: true },
    canEdit: true }));
  await act(async () => button(view, "Replace the event secret").props.onClick());
  assert.deepEqual(issued, []);
  answer = true;
  await act(async () => button(view, "Replace the event secret").props.onClick());
  assert.deepEqual(issued, ["inst 1"]);
});
