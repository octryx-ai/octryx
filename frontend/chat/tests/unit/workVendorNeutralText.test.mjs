// Run: node --import ./tests/unit/register-ts.mjs --test tests/unit/workVendorNeutralText.test.mjs
//
// Plan, transition, close, intake and flow texts name the source they are about, and no vendor without one.
import assert from "node:assert/strict";
import { test } from "node:test";
import { createElement } from "react";
import TestRenderer from "react-test-renderer";

import { closeRefusal } from "../../src/chat/work/WorkItemCloseText.ts";
import { transitionPlanIn, transitionRefusalIn } from "../../src/chat/work/WorkItemTransitionText.ts";
import { bindHint } from "../../src/chat/work/flows/flowText.ts";
import { readPostTargets } from "../../src/chat/work/flows/workFlowsModel.ts";
import { outcomeText } from "../../src/chat/work/intake/intakeRunText.ts";
import { act, load, text } from "./settingsRenderHarness.mjs";

const VENDOR = /Jira|JQL|ServiceNow|Teams/;
const NEUTRAL = ["platform", "", null, undefined, "tickets"];
const LOCALES = ["en", "de"];
const coded = (code) => Object.assign(new Error("raw"), { code });

function render(relative, name, props) {
  let view;
  act(() => { view = TestRenderer.create(createElement(load(relative)[name], props)); });
  const shown = text(view.root);
  act(() => view.unmount());
  return shown;
}

function transitionTexts(locale, sourceType) {
  const plan = (sync) => transitionPlanIn(locale, { source_type: sourceType, work_state: "intake" },
    { sync_policy: { sync_mode: "execute" } }, { source_sync_preview: { effects: [], ...sync } });
  return [
    plan({ blocked_reason: "scope_not_allowed" }).blocked,
    plan({ transition_available: false, transition: "QA" }).blocked,
    plan({ will_mutate_source: true, transition: "QA", effects: [{ kind: "status", value: "QA" }] }).effects[0].text,
    transitionRefusalIn(locale, coded("preview_stale"), sourceType).text,
    transitionRefusalIn(locale, coded("scope_not_allowed"), sourceType).text,
    closeRefusal(locale, coded("transition_not_available"), sourceType),
  ];
}

test("transition and close texts name the item's source, and no vendor for any other item", () => {
  for (const locale of LOCALES) {
    for (const source of NEUTRAL) assert.doesNotMatch(transitionTexts(locale, source).join("\n"), VENDOR, `${locale} ${source}`);
    for (const line of transitionTexts(locale, "jira")) assert.match(line, /Jira/, locale);
  }
  assert.equal(closeRefusal("en", coded("transition_not_available"), "jira"),
    "Jira offers no transition to a done status for this item, so it was not closed.");
  assert.equal(closeRefusal("en", coded("transition_not_available"), null),
    "The source offers no transition to a done status for this item, so it was not closed.");
});

test("the offers of a refused transition are listed under the item's source", () => {
  const shown = (sourceType, offers) => render("chat/work/WorkItemTransitionConfirmation.tsx", "TransitionRefusal",
    { refusal: { text: "Refused.", offers }, sourceType, locale: "en" });
  assert.match(shown("jira", ["Start"]), /Jira offers from the issue's current status:Start/);
  assert.match(shown("", ["Start"]), /The source offers from the issue's current status:Start/);
  assert.match(shown("tickets", []), /Tickets offers no transition/);
});

test("intake run details name the intake's source only when it is given", () => {
  const run = (status, summary) => ({ id: "r", at: null, trigger: "manual", mode: "sync", status, summary, error: null });
  const runs = [
    run("failed", { code: "scope_not_allowed", projects: ["OPS"] }),
    run("blocked", { block_reason: "jql_unbalanced" }),
    run("completed", { filtered_outside_allowlist: true }),
  ];
  for (const locale of LOCALES) {
    for (const entry of runs) {
      assert.doesNotMatch(outcomeText(entry, locale).detail, VENDOR, locale);
      assert.match(outcomeText(entry, locale, "Jira").detail, /Jira/, locale);
    }
  }
});

test("a change plan speaks of the source sync, and of Jira only for a Jira item", () => {
  const plan = {
    id: "p1", version: 1, status: "approved", understood_request: "Fix login", assumptions: [], affected_repositories: [],
    proposed_branches: [], validation_plan: [], security_risks: [], required_approvals: [], reviewer_recommendations: [],
    clarification_questions: [], open_questions: [], rollback_plan: "",
    source_sync_preview: { will_mutate_source: false, comment_body: "Plan approved" },
  };
  const shown = (sourceType) => render("chat/work/WorkChangePlanView.tsx", "WorkChangePlanView", {
    sourceType, selected: plan, newest: plan, previous: null, busyAction: null, canDecide: false, decisionText: "",
    setDecisionText() {}, answerPlan: async () => ({}), decide: async () => {},
  });
  for (const source of NEUTRAL) {
    assert.match(shown(source), /Source sync: preview only.*Approval comment for the sourcePlan approved/s);
    assert.doesNotMatch(shown(source), VENDOR);
  }
  assert.match(shown("jira"), /Jira sync: preview only.*Jira approval commentPlan approved/s);
});

test("places to post name no chat product: the server does not say which one a channel is in", () => {
  for (const locale of LOCALES) assert.doesNotMatch(bindHint(locale), VENDOR);
  assert.equal(readPostTargets({ targets: [{ id: "a" }] })[0].name, "Channel");
  const target = { id: "a", name: "Reports", mayRemove: true, own: true, ceiling: "internal" };
  const shown = render("chat/work/flows/WorkFlowTargets.tsx", "WorkFlowTargets", { targets: [target], onChanged() {} });
  assert.match(shown, /Channels: 1.*Reports.*@Octryx post briefs here/s);
  assert.doesNotMatch(shown, VENDOR);
});
