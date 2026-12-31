import assert from "node:assert/strict";
import { test } from "node:test";
import { load, render, text } from "./renderGuardHarness.mjs";
import { newDraft } from "../../src/features/work/intake/workIntakeDraft.ts";

const empty = { installedWork: { providerWork: [] }, installedFacts: { providerFacts: [] } };
async function steps(draft, stubs = {}) {
  const props = { draft, found: null, workspaceId: "", count: 4, update() {},
    preview: { summary: { imported: 2, skipped_closed: 3, pending_next_run: 5 }, items: [] } };
  const show = async (file, name) => {
    const component = load("chat/work/intake/WorkIntake" + file + ".tsx", { installedBrands: { providerBrands: [] }, ...stubs })[name];
    const view = await render(component, props);
    return text(view.root);
  };
  return [await show("WhatStep", "WhatStep"), await show("HowStep", "HowStep"), await show("SetupSteps", "PreviewStep")];
}

test("unrecognized sources use connector mapping without native filters or preview counts", async () => {
  const draft = newDraft("other", "records");
  assert.deepEqual(draft.what, {});
  const [what, how, preview] = await steps(draft);
  assert.match(what, /Read operation/);
  assert.match(how, /Changes stay in Octryx/);
  assert.doesNotMatch(what + how + preview, /JQL|Tables|Projects|Skipped \(closed\)|Pending next run/);
});

test("uninstalled packs cannot expose native controls even on saved drafts", async () => {
  for (const source of ["jira", "servicenow"]) {
    const [what, how, preview] = await steps(newDraft(source, "input"), empty);
    assert.match(what, /Read operation/);
    assert.match(how, /Changes stay in Octryx/);
    assert.doesNotMatch(what + how + preview, /Projects|Tables|Automation label|Skipped \(closed\)|Pending next run/);
  }
});

test("each installed source exposes its own filters and preview counters", async () => {
  const [issues, mapping, pending] = await steps(newDraft("jira", "input"));
  assert.match(issues, /Projects.*Issue types/);
  assert.match(mapping, /Automation label.*Fields from the connection/);
  assert.match(pending, /Pending next run/);
  const [records, routing, skipped] = await steps(newDraft("servicenow", "input"));
  assert.match(records, /Tables.*Assignment groups/);
  assert.doesNotMatch(routing, /Fields from the connection|Automation label/);
  assert.match(skipped, /Skipped \(closed\)3/);
});

test("draft rules and match counting are scoped to the installed package", () => {
  const model = "features/work/intake/workIntakeDraft.ts";
  const unavailable = load(model, empty);
  for (const key of ["jira", "servicenow", "other"]) {
    const draft = unavailable.newDraft(key, "records");
    assert.equal(unavailable.intakeName(draft), "records");
    assert.equal(unavailable.intakeRules(key), undefined);
    assert.equal(draft.schedule.preset, "manual");
    assert.equal(Object.keys(draft.what).length, 0);
  }
  const { intakeRules, withDiscovery, stepProblem } = load(model);
  assert.equal(intakeRules("jira").canCount({ project_keys: [] }), false);
  assert.equal(intakeRules("jira").canCount({ project_keys: ["A"] }), true);
  assert.equal(intakeRules("servicenow").canCount, undefined);
  const record = newDraft("servicenow", "records");
  const discovery = { source_type: "servicenow", excluded_states: ["closed"] };
  assert.deepEqual(withDiscovery(record, discovery).what.excluded_states, ["closed"]);
  assert.equal(stepProblem(1, { ...record, what: { tables: [] } }), "Pick at least one table.");
  assert.equal(withDiscovery(record, { ...discovery, source_type: "other" }), record);
});
