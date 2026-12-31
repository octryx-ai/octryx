// Run: node --import ./tests/unit/register-ts.mjs --test tests/unit/localeSessions.test.mjs
//
// Coding sessions in German: the detail, the start dialog and the notices change language in place, without another
// request and without touching what a person typed; recorded values stay; English is the default.
import assert from "node:assert/strict";
import { test } from "node:test";
import { createElement } from "react";
import { act, button, item, render, text, workModules } from "./workLocaleSupport.mjs";

const Null = () => null;
const plan = (overrides = {}) => ({
  id: "plan-1", work_item_id: "wi-1", version: 2, status: "approved", title: "Rotate token", understood_request: "", assumptions: [],
  open_questions: [], affected_repositories: [], proposed_branches: [], planned_files: [{ path: "a.py" }], validation_plan: ["pytest"],
  security_risks: [], reviewer_recommendations: [], required_approvals: [], rollback_plan: "", approved_at: "2026-11-05T09:00:00Z",
  ...overrides,
});
const detailOf = (plans) => ({ workItem: null, changePlans: plans, changeUnits: [], reviewerPayload: null, stateEvents: [],
  pipelineTrace: null, reviewEventsPayload: null, auditReport: null, cicdPipelineTraces: null, cicdFindings: null, observability: null });
const sessionOf = (load, plans, overrides = {}) => load("chat/coding/codingSessionModel.ts").buildCodingSessionSummary({
  item: item({ work_state: "planning", source_status: "Open", source_fields: {}, components: [], linked_issues: [], ...overrides }),
  changePlans: plans, changeUnits: [], agentSessions: [], pullRequestUrls: [],
});

test("the start dialog changes language in place and keeps what was typed", () => {
  const { load, speak } = workModules({}, { "/codingSessionPlanRequest": { createCodingSessionPlan: async () => {} } });
  const { CodingSessionStartDialog } = load("chat/coding/CodingSessionStartDialog.tsx");
  const view = render(createElement(CodingSessionStartDialog, { open: true, items: [item()], repositoryProfiles: [],
    onClose() {}, onCreated() {} }));
  assert.match(text(view.root), /Coding · Step 1: change plan.*Validation commands/s);
  const intent = () => view.root.findAllByType("textarea")[0];
  act(() => intent().props.onChange({ target: { value: "Keep my words" } }));
  act(() => button(view.root, "Create change plan and start").props.onClick());
  assert.match(text(view.root), /Add at least one repository\./);
  speak("de");
  assert.match(text(view.root), /Schritt 1: Änderungsplan.*Validierungsbefehle.*Fügen Sie mindestens ein Repository hinzu/s);
  assert.match(text(view.root), /Login fix.*In Progress/s);
  assert.equal(intent().props.value, "Keep my words");
  assert.ok(button(view.root, "Änderungsplan erstellen und starten"));
  speak("en");
  assert.ok(button(view.root, "Create change plan and start"));
  act(() => view.unmount());
});

test("a server refusal in the start dialog is shown as it came", async () => {
  const { load, speak } = workModules({}, { "/codingSessionPlanRequest": {
    createCodingSessionPlan: async () => { throw new Error("Quota used up"); } } });
  const { startText } = load("chat/coding/codingStartGerman.ts");
  speak("de");
  assert.equal(startText("de", "Quota used up"), "Quota used up");
  assert.equal(startText("en", "Cancel"), "Cancel");
});

test("the blocked-start notice follows the language and keeps the key and the blocker code", () => {
  const { load, speak } = workModules();
  const { CodingExecutionNotice } = load("chat/coding/CodingExecutionNotice.tsx");
  const view = render(createElement(CodingExecutionNotice, { notice: { title: "Coding agent was not started", workUrl: "/w",
    blocked: { source_key: "BRD-1", blockers: [{ code: "missing_repo" }] } } }));
  assert.match(text(view.root), /BRD-1 failed coding preflight with blocker missing_repo\./);
  speak("de");
  assert.match(text(view.root), /nicht gestartet.*BRD-1 hat die Coding-Vorprüfung wegen des Hindernisses missing_repo/s);
  assert.doesNotMatch(text(view.root), /preflight|Open Work Item/);
  act(() => view.unmount());
});

test("the session detail changes language in place: steps, start reason tooltip and Work action", () => {
  let requests = 0;
  const { load, speak } = workModules({}, {
    "/CodingReviewWorkspace": { CodingReviewWorkspace: Null },
    "/workCodingApi": { loadCodingReviewEvents: async () => { requests++; return { items: [] }; } },
  });
  const plans = [plan({ status: "ready_for_review", approved_at: null })];
  const { CodingSessionDetail } = load("chat/coding/CodingSessionDetail.tsx");
  const view = render(createElement(CodingSessionDetail, { session: sessionOf(load, plans), detail: detailOf(plans), loading: false,
    activeTab: "details", startingAgent: false, onTabChange() {}, onStartAgent() {}, onRestartAgent() {} }));
  assert.equal(button(view.root, "Start agent").props.title, "Needs an approved plan.");
  assert.match(text(view.root), /Plan v2 · Waiting for review · 1 file planned/);
  speak("de");
  assert.equal(button(view.root, "Agent starten").props.title, "Benötigt einen freigegebenen Plan.");
  assert.match(text(view.root), /Plan v2 wartet auf eine Prüfentscheidung/);
  assert.match(text(view.root), /Plan v2 · Wartet auf Prüfung · 1 Datei geplant/);
  assert.match(text(view.root), /Änderungsplan v2 prüfen/);
  assert.match(text(view.root), /Login fix/);
  assert.doesNotMatch(text(view.root), /Not started|Session evidence|Blockers|No pipeline run/);
  assert.equal(requests, 0);
  act(() => view.unmount());
});

test("next steps and outcomes with a value in them have German words; unknown text stays", () => {
  const { load } = workModules();
  const { nextActionText, statusText } = load("chat/coding/codingDetailText.ts");
  const { planNextAction } = load("chat/coding/codingPlanLifecycle.ts");
  for (const status of ["draft", "ready_for_review", "needs_clarification", "rejected", "superseded"]) {
    for (const questions of [[], ["Which?"]]) {
      const english = planNextAction(plan({ status, open_questions: questions }));
      assert.equal(nextActionText("en", english), english);
      assert.match(nextActionText("de", english), /Änderungsplan/, english);
    }
  }
  assert.equal(nextActionText("de", "Completed · plan v1 · 2 pull requests"), "Abgeschlossen · Plan v1 · 2 Pull Requests");
  assert.equal(nextActionText("de", "Cancelled. No change was made in this session."), "Abgebrochen. In dieser Sitzung wurde nichts geändert.");
  assert.equal(nextActionText("de", "Something new"), "Something new");
  assert.equal(statusText("en", "needs_checkout"), "needs_checkout");
  assert.equal(statusText("de", "needs_checkout"), "Checkout nötig");
  assert.equal(statusText("de", "vendor_state"), "vendor_state");
});

test("the Work action has German words in every state and the same links", () => {
  const { load } = workModules();
  const { codingWorkAction } = load("chat/coding/codingWorkActionModel.ts");
  const cases = [
    ["planned", [plan({ status: "draft" })]], ["planned", [plan({ status: "rejected" })]],
    ["planned", [plan({ status: "needs_clarification", open_questions: ["Which?"] })]],
    ["draft", []], ["needs_replan", [plan()]], ["blocked", [plan()]], ["needs_human_review", [plan()]],
  ];
  for (const [state, plans] of cases) {
    const session = { ...sessionOf(load, plans), state };
    const english = codingWorkAction(session, detailOf(plans), false);
    const german = codingWorkAction(session, detailOf(plans), false, "de");
    assert.equal(german.state, english.state);
    assert.equal(german.planAction?.href, english.planAction?.href);
    for (const field of ["title", "message", "startHint"]) assert.notEqual(german[field], english[field], `${state} ${field}`);
  }
});
