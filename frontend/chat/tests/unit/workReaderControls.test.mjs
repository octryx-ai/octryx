// The Work Item detail for a reader: no control and no read the server answers only to the Work role, also when the
// role is lost while the detail is open.
import assert from "node:assert/strict";
import { test } from "node:test";
import { createElement } from "react";
import { settle } from "./mobileRoleHarness.mjs";
import { act, box, load, noop, render, text } from "./renderGuardHarness.mjs";

const Null = () => null;
const ITEM = { id: "wi-1", project_id: "ws-1", source_type: "platform", source_key: "KEY-1", title: "Item", work_state: "development",
  sync_state: "unchanged", labels: [], fix_versions: [], components: [], linked_issues: [], source_fields: {} };
const WORKFLOW = { id: "wf-1", name: "Delivery", project_id: "ws-1", is_active: true, is_default: true, mappings: {}, sync_policy: {},
  states: [{ key: "development", label: "Development" }, { key: "review", label: "Review" }] };
const PLAN = {
  id: "plan-1", work_item_id: "wi-1", workflow_id: null, supersedes_plan_id: null, version: 1, status: "needs_clarification", title: "Plan",
  understood_request: "The request", assumptions: [], open_questions: ["Which environment?"], affected_repositories: [], change_units: [],
  proposed_branches: [], planned_files: [], validation_plan: [], security_risks: [], reviewer_recommendations: [], required_approvals: [],
  expected_prs: [], rollback_plan: "", trace_refs: [], evidence: {}, source_sync_preview: {}, created_by: "u1",
  created_at: "2026-10-01T12:00:00", updated_at: "2026-10-01T12:00:00",
};

async function openDetail(canManage, item = ITEM) {
  const operatorReads = [];
  const access = load("chat/work/workAccess.ts");
  const { WorkItemDetailPanel } = load("chat/work/WorkItemDetailPanel.tsx", {
    workAccess: access,
    SidePanel: { SidePanel: (props) => createElement("div", null, props.headerActions, props.children) },
    WorkItemRuns: { WorkItemRuns: Null }, WorkItemRunStart: { WorkItemRunStart: box("run-start") },
    workApi: { loadWorkItemLifecycle: async () => null },
    workChangePlanApi: {
      loadWorkItemChangeUnits: async () => [], loadWorkItemChangePlans: async () => [PLAN],
      loadReviewerRecommendations: async () => {
        operatorReads.push("reviewers");
        return { missing_setup: [], overrides: [], recommendations: [] };
      },
    },
    incidentApi: {
      loadAnalysis: async () => { operatorReads.push("analysis"); return { status: "none", analysis: null }; },
      loadAnalysisSettings: async () => ({ runner: "governed" }),
    },
  }, {
    window: { location: { origin: "http://localhost" }, localStorage: { getItem: () => null }, addEventListener: noop, removeEventListener: noop },
    document: { getElementById: () => null, addEventListener: noop, removeEventListener: noop, activeElement: null },
  });
  const Detail = ({ allowed }) => createElement(access.WorkAccessContext.Provider, { value: allowed },
    createElement(WorkItemDetailPanel, { item, workflows: [WORKFLOW], onClose: noop }));
  const view = await render(Detail, { allowed: canManage });
  await settle();
  return {
    view, operatorReads,
    setRole: async (allowed) => { await act(async () => { view.update(createElement(Detail, { allowed })); }); await settle(); },
    byTestId: (id) => view.root.findAll((node) => typeof node.type === "string" && node.props["data-testid"] === id),
    labels: () => view.root.findAll((node) => node.type === "button").map(text),
    fields: () => view.root.findAll((node) => node.type === "textarea"),
  };
}

const OPERATOR_LABELS = ["New version", "Approve v1", "Clarify", "Reject", "Generate v2 from answers", "Start analysis"];

function assertReaderView(detail) {
  for (const label of OPERATOR_LABELS) assert.ok(!detail.labels().includes(label), label);
  assert.equal(detail.fields().length, 0, "no answer and no decision note");
  for (const id of ["work-item-start-workflow", "work-item-start-section", "work-item-transition", "run-start", "analysis-start",
    "work-detail-reviewers"]) assert.equal(detail.byTestId(id).length, 0, id);
  assert.match(text(detail.view.root), /The request/, "the plan stays readable");
  assert.match(text(detail.view.root), /Which environment\?/);
  assert.match(text(detail.view.root), /Waits for someone who may answer these questions\./);
  assert.doesNotMatch(text(detail.view.root), /This version is decided/);
}

test("the Work role keeps every control of the detail", async () => {
  const detail = await openDetail(true);
  for (const label of OPERATOR_LABELS) assert.ok(detail.labels().includes(label), label);
  assert.equal(detail.fields().length, 2);
  assert.equal(detail.byTestId("work-detail-reviewers").length, 1);
  assert.deepEqual([...detail.operatorReads].sort(), ["analysis", "reviewers"]);
  act(() => detail.view.unmount());
});

test("a reader sees the plan and its questions, but no operator control, read or load error", async () => {
  const detail = await openDetail(false);
  assertReaderView(detail);
  assert.deepEqual(detail.operatorReads, []);
  assert.equal(detail.byTestId("analysis-reader").length, 1);
  assert.equal(detail.view.root.findAll((node) => node.props.role === "alert").length, 0);
  act(() => detail.view.unmount());
});

test("what the item itself records stays visible to a reader: its analysis note and its reviewers", async () => {
  const source_fields = { platform_notes: [{ kind: "analysis", note: "The cache was full." }], reviewers: ["Recorded reviewer"] };
  const detail = await openDetail(false, { ...ITEM, source_fields });
  assert.match(text(detail.byTestId("analysis-note")[0]), /The cache was full\./);
  assert.match(text(detail.byTestId("work-detail-reviewers")[0]), /Recorded reviewer/);
  assert.deepEqual(detail.operatorReads, []);
  act(() => detail.view.unmount());
});

test("losing the Work role removes the open start form and keeps what was typed readable", async () => {
  const detail = await openDetail(true);
  await act(async () => { detail.byTestId("work-item-start-workflow")[0].props.onClick(); });
  assert.equal(detail.byTestId("work-item-start-section").length, 1);
  assert.equal(detail.byTestId("work-item-transition").length, 1);
  await act(async () => { detail.fields()[0].props.onChange({ target: { value: "Staging only." } }); });
  await detail.setRole(false);
  assertReaderView(detail);
  assert.match(text(detail.byTestId("clarification-unsent")[0]), /Staging only\./);
  act(() => detail.view.unmount());
});
