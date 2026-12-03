// The child sessions panel and the Workspace's child session settings: what the API answers becomes what is shown.
import assert from "node:assert/strict";
import { test } from "node:test";

import {
  childrenDefaultsText,
  childrenValue,
  readChildrenSettings,
} from "../../src/admin/components/workspaceSettings/childrenSettingsModel.ts";
import {
  costText,
  isActive,
  readChildren,
  stateLabel,
  summaryText,
} from "../../src/chat/children/childSessionsModel.ts";

const ANSWER = {
  session_id: "parent-1",
  children: [
    { session_id: "c1", title: "Map the order API", state: "running", read_only: true, budget_usd: "2",
      spent_usd: "0.5", report: "", report_withheld: null },
    { session_id: "c2", title: "Check the tests", state: "finished", read_only: false, budget_usd: null,
      paths: ["src/*", 7], spent_usd: "1.25", report: "Two tests fail.", report_withheld: "stopped" },
  ],
};

test("the panel reads each child with its state, cost and report", () => {
  const [running, finished] = readChildren(ANSWER);

  assert.equal(running.readOnly, true);
  assert.deepEqual([running.paths, finished.paths], [[], ["src/*"]]);
  assert.equal(stateLabel(running.state), "Running");
  assert.equal(costText(running), "0.50 USD of 2.00 USD");
  assert.equal(costText(finished), "1.25 USD");
  assert.equal(finished.report, "Two tests fail.");
  assert.equal(finished.reportWithheld, "stopped");
  assert.deepEqual([isActive(running), isActive(finished)], [true, false]);
  assert.equal(summaryText([running, finished]), "1 of 2 child sessions still running or waiting");
  assert.equal(summaryText([finished]), "1 child session, all ended");
});

test("a malformed answer shows no children", () => {
  assert.deepEqual(readChildren({ children: "nope" }), []);
  assert.deepEqual(readChildren(null), []);
});

test("the settings form keeps empty fields as defaults and refuses what the API would refuse", () => {
  const settings = readChildrenSettings({ defaults: { max_parallel: 3, max_total: 24 }, max_parallel_ceiling: 10,
    max_parallel: 4, max_total: null, default_budget_usd: 2.5, max_budget_usd: null, server_runners_off: true });

  assert.equal(settings.max_parallel, 4);
  assert.equal(settings.serverRunnersOff, true);
  assert.equal(childrenDefaultsText(settings), "empty = 3 at once (at most 10), 24 in all, no budget");
  assert.equal(childrenValue("", true), null);
  assert.equal(childrenValue("12", true), 12);
  assert.equal(childrenValue("2.5", true), "invalid");
  assert.equal(childrenValue("2.5", false), 2.5);
  assert.equal(childrenValue("0", false), "invalid");
  assert.equal(childrenValue("lots", false), "invalid");
});
