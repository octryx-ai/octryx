// Run: node --import ./tests/unit/register-ts.mjs --test tests/unit/workTrends.test.mjs
//
// Work › Epics: the Workspace's trends by week and a brief's month comparison; names and numbers are invented.
import assert from "node:assert/strict";
import { test } from "node:test";
import { createElement } from "react";
import TestRenderer from "react-test-renderer";

import {
  barHeights,
  changeText,
  readMonthTrends,
  readWorkspaceTrends,
  subjectName,
  workspaceTrendsPath,
} from "../../src/chat/work/trendViewModel.ts";
import { readBrief } from "../../src/chat/work/flows/workFlowsModel.ts";
import { byTestId, load, server, text } from "./workCodingSupport.mjs";

const { act } = TestRenderer;
globalThis.IS_REACT_ACT_ENVIRONMENT = true;

const WEEKS = ["2026-11-16", "2026-11-23", "2026-11-30"];
const TRENDS = {
  weeks: WEEKS,
  team: { key: "workspace", kind: "team", label: null, opened: [1, 2, 3], closed: [0, 1, 1], blocked: 1, cycle_days_avg: 2 },
  people: [{ key: "p:aaaaaa111111", kind: "person", label: "Dana Example", opened: [0, 1, 2], closed: [0, 0, 1], blocked: 0,
    cycle_days_avg: null }],
  customers: [
    { key: "jsm:org:7", kind: "customer", label: "Acme Retail", opened: [1, 1, 2], closed: [0, 0, 0], blocked: 0 },
    { key: "p:bbbbbb222222", kind: "requester", label: null, opened: [0, 0, 1], closed: [0, 0, 0], blocked: 0 },
    { key: "", kind: "customer", label: "No key" },
  ],
};
const MONTH = {
  days: 30, team: { opened: { now: 9, before: 7 }, closed: { now: 5, before: 6 }, blocked: { now: 1, before: 0 } },
  customers: [
    { kind: "customer", key: "jsm:org:7", label: "Acme Retail", now: 9, before: 3, change: "rise" },
    { kind: "requester", key: "p:cccccc333333", label: null, now: 0, before: 4, change: "fall" },
  ],
};

test("the endpoint maps to weekly series; short or missing weeks read as zero and keyless rows drop", () => {
  const trends = readWorkspaceTrends({ ...TRENDS, people: [{ ...TRENDS.people[0], opened: [5] }] });
  assert.deepEqual(trends.people[0].opened, [5, 0, 0]);
  assert.deepEqual(trends.customers.map((row) => row.kind), ["customer", "requester"]);
  assert.equal(trends.team.opened.length, 3);
  assert.equal(workspaceTrendsPath("ws 1"), "/api/v1/secure-work/trends?project_id=ws%201");
  assert.deepEqual(barHeights([0, 2, 4]), [0, 50, 100]);
});

test("a requester is always named as one, and an unresolved subject shows only a short key", () => {
  assert.equal(subjectName({ kind: "requester", key: "p:bbbbbb222222", label: "Pat Example" }), "Pat Example (requester)");
  assert.equal(subjectName({ kind: "requester", key: "p:bbbbbb222222", label: null }), "A requester (bbbbbb)");
  assert.equal(subjectName({ kind: "customer", key: "jsm:org:7", label: null }), "A customer (jsm:org:7)");
  assert.equal(subjectName({ kind: "customer", key: "jsm:org:7", label: "Acme Retail" }), "Acme Retail");
});

test("a brief carries its month comparison with the same wording as the post", () => {
  const brief = readBrief({ flow: { name: "Daily" }, run: {}, brief: {}, trends: MONTH });
  const [acme, requester] = brief.trends.customers;
  assert.equal(changeText(acme), "3× the requests of the month before (9 against 3)");
  assert.equal(changeText(requester), "fewer requests than the month before (0 against 4)");
  assert.equal(readBrief({ flow: {}, run: {}, brief: {} }).trends, null);
  assert.equal(readMonthTrends({ days: 30 }).team.opened.now, 0);
});

test("rendered: the workspace trends show the team, load per person and requests per customer", async () => {
  const srv = server(() => ({ status: 200, body: TRENDS }));
  const { WorkspaceTrendsSection } = load("chat/work/WorkTrends.tsx", { fetch: srv.fetch, performance });
  let view;
  await act(async () => { view = TestRenderer.create(createElement(WorkspaceTrendsSection, { workspaceId: "ws-1" })); });
  assert.deepEqual(srv.calls.map((call) => call.url), ["/api/v1/secure-work/trends?project_id=ws-1"]);
  const rows = byTestId(view, "work-trends-row").map(text);
  assert.deepEqual(rows, ["New items6 new", "Dana Example3 taken on", "Acme Retail4 requests",
    "A requester (bbbbbb)1 requests"]);
  const headings = view.root.findAll((node) => /^h[1-6]$/.test(node.type)).map((node) => [node.type, text(node)]);
  assert.deepEqual(headings, [["h2", "The team"], ["h2", "Load per person"], ["h2", "Requests per customer"]],
    "the groups follow the page's h1 without skipping a level");
  act(() => view.unmount());
});

test("rendered: an empty Workspace says nothing was counted yet", async () => {
  const srv = server(() => ({ status: 200, body: { weeks: WEEKS, team: null, people: [], customers: [] } }));
  const { WorkspaceTrendsSection } = load("chat/work/WorkTrends.tsx", { fetch: srv.fetch, performance });
  let view;
  await act(async () => { view = TestRenderer.create(createElement(WorkspaceTrendsSection, { workspaceId: "ws-1" })); });
  assert.equal(byTestId(view, "work-trends-empty").length, 1);
  act(() => view.unmount());
});
