import assert from "node:assert/strict";
import { test } from "node:test";
import { workEmptyStateFor, workListGap } from "../../src/chat/work/workEmptyStates.ts";
import { EMPTY_WORK_FILTERS } from "../../src/chat/work/workUtils.ts";

const words = (content) => [content.eyebrow, content.title, content.body, ...content.actions.map((entry) => entry.label)].join(" ");
const ITEMS = [{ id: "wi-1" }];

test("an empty Workspace names no vendor and calls an external system optional", () => {
  const content = workEmptyStateFor(false, "empty");
  assert.match(content.title, /No work items yet/);
  assert.match(content.body, /optional/);
  assert.doesNotMatch(words(content), /Jira|ServiceNow/);
  assert.deepEqual(content.actions.map((entry) => entry.action), ["openSyncSettings", "openConnectors"]);
});

test("the gap says why a list is empty: nothing there, a filter, or nothing assigned to the person", () => {
  assert.equal(workListGap([], EMPTY_WORK_FILTERS, "mine"), "empty", "an identity without items is no filter");
  assert.equal(workListGap([], { ...EMPTY_WORK_FILTERS, search: "x" }, "all"), "empty");
  assert.equal(workListGap(ITEMS, { ...EMPTY_WORK_FILTERS, labels: ["a"] }, "mine"), "filtered");
  assert.equal(workListGap(ITEMS, { ...EMPTY_WORK_FILTERS, search: "x" }, "all"), "filtered");
  assert.equal(workListGap(ITEMS, { ...EMPTY_WORK_FILTERS, search: "  " }, "mine"), "unassigned", "blank search filters nothing");
});

test("only a set filter is blamed on the filters", () => {
  assert.match(workEmptyStateFor(true, "filtered").title, /filters/);
  assert.deepEqual(workEmptyStateFor(true, "filtered").actions.map((entry) => entry.action), ["resetFilters", "openSyncSettings"]);
  for (const intakes of [true, false]) {
    for (const gap of ["empty", "unassigned"]) assert.doesNotMatch(words(workEmptyStateFor(intakes, gap)), /filters/);
  }
  const unassigned = workEmptyStateFor(true, "unassigned");
  assert.match(unassigned.title, /assigned to you/);
  assert.deepEqual(unassigned.actions.map((entry) => entry.action), ["showAllItems"]);
});

test("German changes the words, never the offered actions", () => {
  for (const intakes of [true, false]) {
    for (const gap of ["empty", "filtered", "unassigned"]) {
      const [english, german] = [workEmptyStateFor(intakes, gap), workEmptyStateFor(intakes, gap, "de")];
      assert.notEqual(german.title, english.title);
      assert.notEqual(german.body, english.body);
      assert.deepEqual(german.actions.map((entry) => entry.action), english.actions.map((entry) => entry.action));
    }
  }
});

test("German calls the way to a connection what the setup guide calls it", () => {
  assert.deepEqual(workEmptyStateFor(false, "empty", "de").actions.map((entry) => entry.label), ["Eingang öffnen", "Verbindungen öffnen"]);
});

test("an intake that imported nothing leads to Intake", () => {
  assert.match(workEmptyStateFor(true, "empty").title, /intake has not imported/);
});
