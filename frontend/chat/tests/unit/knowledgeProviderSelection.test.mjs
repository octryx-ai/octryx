// Build-time selections are independent of a server reporting more connector kinds.
import assert from "node:assert/strict";
import { test } from "node:test";
import { providerKnowledge } from "../../src/features/providers/installedKnowledge.ts";
import { loadWithRequests } from "./codingChangesSupport.mjs";

for (const keys of [[], ["jira"], ["servicenow"], ["confluence"], ["git_repository"], ["kubernetes"], ["custom_rest"], ["confluence", "jira", "servicenow"]]) {
  test("Knowledge scope selection: " + (keys.join(", ") || "none"), () => {
    const packs = providerKnowledge.filter((entry) => keys.includes(entry.kind));
    const installed = { "/providers/installedKnowledge": { providerKnowledge: packs } };
    const model = loadWithRequests("../../admin/components/workspaceKnowledge/connectorFormModel.ts", installed);
    assert.deepEqual([...model.CONNECTOR_KINDS], keys);
    const form = model.initialForm(null);
    assert.equal(form.kind, keys[0] ?? "");
    assert.equal("config" in model.validate({ ...form, kind: "kubernetes", key: "cluster", cluster: "main" }), keys.includes("kubernetes"));
    const { configOf } = loadWithRequests("../../features/workspaceKnowledge/connectorConfig.ts", installed);
    for (const kind of ["kubernetes", "custom_rest", "git_repository"]) {
      if (!keys.includes(kind)) {
        assert.throws(() => configOf({ kind, scope: {} }), /not installed/);
        assert.throws(() => model.initialForm({ kind, scope: {} }), /not installed/);
      }
    }
    for (const kind of ["jira", "confluence", "servicenow"]) {
      const result = model.validate({ ...form, kind, key: "sync", keys: "ABC", tables: ["incident"] });
      assert.equal("config" in result, keys.includes(kind));
    }
  });
}
