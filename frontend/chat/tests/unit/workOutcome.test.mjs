// Run: node --import ./tests/unit/register-ts.mjs --test tests/unit/workOutcome.test.mjs
//
// Work › Epics: an Epic's and the Workspace's delivery outcomes as the backend sums them; names and numbers are invented.
import assert from "node:assert/strict";
import { test } from "node:test";
import { createElement } from "react";
import TestRenderer from "react-test-renderer";

import {
  dollarsText,
  leadText,
  outcomeFacts,
  percentText,
  readOutcome,
  readWorkspaceOutcome,
  roundsText,
  workspaceOutcomesPath,
} from "../../src/chat/work/outcomeViewModel.ts";
import { byTestId, load, server, text } from "./workCodingSupport.mjs";

const { act } = TestRenderer;
globalThis.IS_REACT_ACT_ENVIRONMENT = true;

const OUTCOME = {
  days: 90, merged: 4, first_pass_rate: 0.5, merged_after_rounds: { 1: 1, 2: 1, 3: 0, "4+": 1 }, merged_unreviewed: 1,
  review_rounds_avg: 1.75, lead_hours_avg: 20, reverted: 1, revert_rate: 0.25, cost_api_usd_per_merged: 0.5,
  cost_seat_equivalent_usd_per_merged: 3, first_checks: 3, first_time_green_rate: 0.6667,
};
const EPIC = { epic: { id: "e1", key: "OCX-1", title: "Totals" }, summary: { total: 0 }, stories: [], outcome: OUTCOME };

test("the endpoint maps to an outcome; junk is no outcome and missing numbers are not invented", () => {
  const outcome = readOutcome(OUTCOME);
  assert.deepEqual([outcome.merged, outcome.rounds["4+"], outcome.unreviewed, outcome.costSeatPerMerged], [4, 1, 1, 3]);
  assert.equal(readOutcome(null), null);
  const bare = readOutcome({ merged: 0 });
  assert.deepEqual([bare.firstPassRate, bare.costApiPerMerged, bare.rounds["1"]], [null, null, 0]);
  assert.equal(workspaceOutcomesPath("ws 1"), "/api/v1/secure-work/outcomes?project_id=ws%201");
});

test("rates, lead time and dollars read as people say them; none reads as a dash", () => {
  assert.deepEqual([percentText(0.6667), percentText(null)], ["67%", "—"]);
  assert.deepEqual([leadText(20), leadText(60), leadText(null)], ["20 h", "2.5 days", "—"]);
  assert.deepEqual([dollarsText(0.5), dollarsText(null)], ["$0.50", "—"]);
  assert.equal(roundsText(readOutcome(OUTCOME)), "1: 1 · 2: 1 · 3: 0 · 4+: 1 · no review: 1");
});

test("API dollars and seat use at list price are two numbers, never one", () => {
  const cost = outcomeFacts(readOutcome(OUTCOME)).find((fact) => fact.label === "Cost per merged change");
  assert.deepEqual([cost.value, cost.detail], ["API $0.50", "Seat use at list price $3.00"]);
});

test("the workspace answer lists its epics and drops rows without a key", () => {
  const outcome = readWorkspaceOutcome({ ...OUTCOME, epics: [{ ...OUTCOME, epic_key: "OCX-1" }, { merged: 2 }] });
  assert.deepEqual(outcome.epics.map((epic) => [epic.epicKey, epic.merged]), [["OCX-1", 4]]);
});

test("rendered: the epic shows its outcome from the progress read, without a second request", async () => {
  const srv = server(() => ({ status: 200, body: EPIC }));
  const { WorkEpicsPage } = load("chat/work/WorkEpicsPage.tsx", { fetch: srv.fetch, performance });
  const items = [{ id: "e1", source_key: "OCX-1", title: "Totals", issue_type: "Epic" }];
  let view;
  await act(async () => { view = TestRenderer.create(createElement(WorkEpicsPage, { items, onOpenItem: () => {} })); });
  assert.equal(srv.calls.length, 1);
  const facts = text(byTestId(view, "work-outcome")[0]);
  for (const part of ["Merged changes4", "First pass50%", "Lead time20 h", "API $0.50", "Seat use at list price $3.00",
    "First check green67%"]) assert.ok(facts.includes(part), part);
  act(() => view.unmount());
});

test("rendered: the workspace view sums every epic and lists each; no merge yet says so", async () => {
  const body = { ...OUTCOME, epics: [{ ...OUTCOME, epic_key: "OCX-1" }, { ...OUTCOME, merged: 1, epic_key: "OCX-7" }] };
  const srv = server(() => ({ status: 200, body }));
  const { WorkspaceOutcomeSection } = load("chat/work/WorkOutcome.tsx", { fetch: srv.fetch, performance });
  let view;
  await act(async () => { view = TestRenderer.create(createElement(WorkspaceOutcomeSection, { workspaceId: "ws-1" })); });
  assert.deepEqual(srv.calls.map((call) => call.url), ["/api/v1/secure-work/outcomes?project_id=ws-1"]);
  const section = text(byTestId(view, "work-outcome-workspace")[0]);
  assert.ok(section.includes("Outcome in this Workspace") && section.includes("OCX-7"));
  act(() => view.unmount());

  const quiet = server(() => ({ status: 200, body: { days: 90, merged: 0, epics: [] } }));
  const fresh = load("chat/work/WorkOutcome.tsx", { fetch: quiet.fetch, performance });
  await act(async () => { view = TestRenderer.create(createElement(fresh.WorkspaceOutcomeSection, { workspaceId: "ws-2" })); });
  assert.match(text(byTestId(view, "work-outcome-empty")[0]), /No merged change in the last 90 days yet/);
  act(() => view.unmount());
});

test("rendered: a failed workspace read says so instead of showing numbers", async () => {
  const srv = server(() => ({ status: 500, body: { detail: "down" } }));
  const { WorkspaceOutcomeSection } = load("chat/work/WorkOutcome.tsx", { fetch: srv.fetch, performance });
  let view;
  await act(async () => { view = TestRenderer.create(createElement(WorkspaceOutcomeSection, { workspaceId: "ws-3" })); });
  assert.match(text(view.root), /could not be loaded/);
  assert.equal(byTestId(view, "work-outcome").length, 0);
  act(() => view.unmount());
});
