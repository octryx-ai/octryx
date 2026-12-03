// Settings › Workspace › Integrations: the server's answer is read strictly; a key's secret is only read from the
// answer that issued it.
import assert from "node:assert/strict";
import { test } from "node:test";

const { costCapValue, keyState, readCallbackSecret, readIntegrations, readIssuedKey, toggledScope } = await import(
  "../../src/admin/components/workspaceIntegrations/workspaceIntegrationsModel.ts");

const KEY = { id: "k1", name: "production", key_prefix: "oek_abcdefgh", scopes: ["sessions:read"],
  created_at: "2026-11-01T09:00:00+00:00", last_used_at: null, expires_at: null, revoked_at: null };

test("an answer with integrations and keys is read", () => {
  const read = readIntegrations({ items: [{ id: "i1", name: "Order portal", scopes: ["sessions:read"], keys: [KEY] }],
    scopes: ["read", "sessions:read"] });
  assert.equal(read.items[0].name, "Order portal");
  assert.equal(read.items[0].keys[0].prefix, "oek_abcdefgh");
  assert.deepEqual(read.scopes, ["read", "sessions:read"]);
});

test("an answer that is not a list of integrations is refused", () => {
  assert.equal(readIntegrations({ items: "nope" }), null);
  assert.equal(readIntegrations({ items: [{ id: "i1" }] }), null);
  assert.equal(readIntegrations({ items: [{ id: "i1", name: "x", keys: [{}] }] }), null);
});

test("the issued secret comes only from an answer that carries it", () => {
  assert.deepEqual(readIssuedKey("i1", { ...KEY, api_key: "oek_secret" }),
    { integrationId: "i1", name: "production", secret: "oek_secret" });
  assert.equal(readIssuedKey("i1", KEY), null);
});

test("a key is active, revoked or expired", () => {
  const now = new Date("2026-11-28T12:00:00Z");
  const read = (fields) => readIntegrations({ items: [{ id: "i", name: "n", keys: [{ ...KEY, ...fields }] }] }).items[0].keys[0];
  assert.equal(keyState(read({}), now), "active");
  assert.equal(keyState(read({ revoked_at: "2026-11-02T00:00:00+00:00" }), now), "revoked");
  assert.equal(keyState(read({ expires_at: "2026-11-27T00:00:00+00:00" }), now), "expired");
});

test("toggling a scope adds it in order or removes it", () => {
  assert.deepEqual(toggledScope(["sessions:read"], "read"), ["read", "sessions:read"]);
  assert.deepEqual(toggledScope(["read", "sessions:read"], "read"), ["sessions:read"]);
});

test("the callback settings and the cost cap are read; a new callback secret only from its answer", () => {
  const read = readIntegrations({ items: [{ id: "i1", name: "Portal", keys: [], callback_hosts: ["hooks.example.com"],
    has_callback_secret: true, daily_cost_cap_usd: 2.5 }] }).items[0];
  assert.deepEqual([read.callbackHosts, read.hasCallbackSecret, read.dailyCostCapUsd], [["hooks.example.com"], true, 2.5]);
  const bare = readIntegrations({ items: [{ id: "i1", name: "Portal", keys: [] }] }).items[0];
  assert.deepEqual([bare.callbackHosts, bare.hasCallbackSecret, bare.dailyCostCapUsd], [[], false, null]);
  assert.equal(readCallbackSecret("i1", { callback_secret: "ocb_x" }).secret, "ocb_x");
  assert.equal(readCallbackSecret("i1", {}), null);
});

test("a cost cap is empty (none) or a non-negative number", () => {
  assert.equal(costCapValue(""), null);
  assert.equal(costCapValue(" 3.5 "), 3.5);
  assert.equal(costCapValue("-1"), undefined);
  assert.equal(costCapValue("ten"), undefined);
});
