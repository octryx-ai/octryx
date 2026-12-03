// A plugin's MCP token: the activation's token shows once in the panel, a Workspace admin replaces it after a
// confirmation, a reader sees no button.
import assert from "node:assert/strict";
import { test } from "node:test";
import { createElement } from "react";
import { act, text } from "./settingsRenderHarness.mjs";
import { createAsync } from "./adminGuardRenderers.mjs";
import { loadStubbed } from "./adminGuardStubLoader.mjs";
import { button } from "./adminGuardTreeReaders.mjs";

const install = { id: "inst-1", plugin: "acme.mailbox", workspace_id: "w1", mcp_token_set: true };

function load(rotateMcpToken, confirm = () => true) {
  return loadStubbed("admin/components/plugins/PluginMcpToken.tsx", [], { window: { confirm } },
    { "./pluginsApi": { rotateMcpToken } }).PluginMcpToken;
}

test("the token from switching on shows once, and a replaced one takes its place", async () => {
  const rotated = [];
  const PluginMcpToken = load(async (plugin, workspace) => {
    rotated.push([plugin, workspace]);
    return { install_id: "inst-1", plugin, mcp_token: "second-token-value" };
  });
  const view = await createAsync(createElement(PluginMcpToken, { install, canEdit: true, issued: "first-token-value" }));
  assert.ok(text(view.root).includes("first-token-value"));
  await act(async () => button(view, "Replace the MCP token").props.onClick());
  assert.deepEqual(rotated, [["acme.mailbox", "w1"]]);
  const shown = text(view.root);
  assert.ok(shown.includes("second-token-value") && !shown.includes("first-token-value"));
});

test("a set token is never shown again, and replacing it asks first", async () => {
  const rotated = [];
  let answer = false;
  const PluginMcpToken = load(async (plugin) => { rotated.push(plugin); return { mcp_token: "next" }; }, () => answer);
  const view = await createAsync(createElement(PluginMcpToken, { install, canEdit: true }));
  assert.ok(!text(view.root).includes("shown only now"));
  await act(async () => button(view, "Replace the MCP token").props.onClick());
  assert.deepEqual(rotated, []);
  answer = true;
  await act(async () => button(view, "Replace the MCP token").props.onClick());
  assert.deepEqual(rotated, ["acme.mailbox"]);
});

test("without a token the panel says the tools refuse, and a reader gets no button", async () => {
  const PluginMcpToken = load(async () => { throw new Error("not called"); });
  const view = await createAsync(createElement(PluginMcpToken, { install: { ...install, mcp_token_set: false },
    canEdit: false }));
  assert.ok(text(view.root).includes("refuse until one is issued"));
  assert.equal(view.root.findAll((node) => node.type === "button").length, 0);
});
