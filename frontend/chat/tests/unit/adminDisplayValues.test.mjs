// Run: node --import ./tests/unit/register-ts.mjs --test tests/unit/adminDisplayValues.test.mjs
import assert from "node:assert/strict";
import { test } from "node:test";

import * as badges from "../../src/admin/components/agentsWorkflows/badgeLabels.ts";
import * as roleNames from "../../src/admin/components/agentsWorkflows/canvas/designer/inspector/nodeDefaults.ts";
import * as channels from "../../src/admin/components/channelTypes.ts";
import * as webhooks from "../../src/admin/components/webhookTypes.ts";

test("a channel keeps a stable key and reads its state from the switch first", () => {
  assert.equal(channels.channelKey({ id: 0, plugin_id: "slack", name: "Dev" }), "0");
  assert.equal(channels.channelKey({ id: null, plugin_id: "slack", name: "Dev" }), "slack-Dev");
  assert.equal(channels.channelState({ enabled: false, status: "running" }), "Off");
  assert.equal(channels.channelState({ enabled: true, status: "running" }), "Running");
  assert.equal(channels.channelState({ enabled: true, status: "stopped" }), "Enabled");
});

test("a webhook status reads in words and an absent one stays empty", () => {
  assert.equal(webhooks.statusWords("dead_letter"), "Dead letter");
  for (const absent of [null, undefined, "", "_"]) assert.equal(webhooks.statusWords(absent), "");
});

test("badge labels use sentence case and never guess an unknown capability class", () => {
  assert.equal(badges.sentenceCase("built-in"), "Built-in");
  assert.equal(badges.sentenceCase("✓ ok"), "✓ Ok");
  assert.equal(badges.sentenceCase("3 keys"), "3 keys");
  assert.deepEqual(["read_only", "change", "deliver"].map(badges.classLabel), ["Read-only", "Change", "Deliver"]);
  for (const unknown of ["admin", "toString", null]) assert.equal(badges.classLabel(unknown), "Unknown class");
});

test("a new role takes the first free name", () => {
  assert.equal(roleNames.nextRoleName({}), "role");
  assert.equal(roleNames.nextRoleName({ role: {}, "role-2": {} }), "role-3");
});

test("renaming a role keeps the order and refuses taken or invalid names", () => {
  const roles = { backend: { agent: "a" }, test: { agent: "b" } };
  assert.deepEqual(Object.entries(roleNames.renameRole(roles, "backend", "api")), [["api", roles.backend], ["test", roles.test]]);
  for (const refused of ["backend", "test", "", "2nd", "Has Space", `a${"b".repeat(40)}`])
    assert.equal(roleNames.renameRole(roles, "backend", refused), roles);
});
