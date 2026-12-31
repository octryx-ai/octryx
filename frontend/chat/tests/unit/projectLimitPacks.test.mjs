import assert from "node:assert/strict";
import { test } from "node:test";
import { buildLimits, draftFromAccess, savedProjectLimitCount } from "../../src/admin/components/projectsTab/ProjectConnectorSettingsHelpers.ts";
import { load } from "./renderGuardHarness.mjs";

const access = (project_limits) => ({ project_limits, project_enabled: true, limit_fields: Object.keys(project_limits) });

test("unavailable and unknown structured limits survive an unrelated access edit", () => {
  const model = load("admin/components/projectsTab/ProjectConnectorSettingsHelpers.ts", { installedLimits: { providerLimits: [] } });
  const stored = { confluence_allowed_pages: [{ id: "42", include_children: true }], other_allowed_docs: [{ path: "a" }] };
  const draft = model.draftFromAccess(access(stored));
  assert.deepEqual(JSON.parse(JSON.stringify(model.buildLimits({ ...draft, enabled: false }, Object.keys(stored)))), stored);
});

test("installed limits preserve disabled entries, titles containing punctuation and whole-space grants", () => {
  const stored = { bitbucket_allowed_repos: [{ project_key: "DEMO", repo_slug: "demo", enabled: false }],
    confluence_allowed_pages: [{ id: "1", title: "A, B | C", space_key: "S", include_children: false }] };
  assert.deepEqual(buildLimits(draftFromAccess(access(stored)), Object.keys(stored)), stored);
  assert.equal(savedProjectLimitCount(access({ confluence_allowed_pages: [{ whole_space: true, space_key: "S" }] })), 1);
});
