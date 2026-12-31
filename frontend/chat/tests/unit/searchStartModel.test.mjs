// Run: node --import ./tests/unit/register-ts.mjs --test tests/unit/searchStartModel.test.mjs
//
// UI check (K-Search): Knowledge › Search before the first search shows documents the server listed for this reader and
// the sources with their state. The rules, without React.
import assert from "node:assert/strict";
import { test } from "node:test";
import {
  documentSuggestions, START_SOURCE_LIMIT, startSources, SUGGESTION_LIMIT,
} from "../../src/admin/components/workspaceKnowledge/search/searchStartModel.ts";

const NOW = Date.parse("2026-11-09T12:00:00Z");
const synced = { state: "completed", started_at: "2026-11-09T10:00:00Z", finished_at: "2026-11-09T10:05:00Z" };
const connector = (key, kind, scope = {}, overrides = {}) => ({
  connector_key: key, kind, scope, products: [], version: null, max_items_per_run: 100, state: "active", cursor: {},
  schedule: { enabled: true, interval_minutes: 60, instance_enabled: true }, running: false, last_run: synced, served_items: 5,
  ...overrides,
});
const listed = (id, title, extra = {}) => ({
  source_id: id, source_key: id, display_title: title, revision_count: 1, latest_revision_ordinal: 1, ...extra,
});

test("suggestions are the listed titles in the server's order, unchanged; the search leaves a file ending out", () => {
  const documents = [
    listed("1", " Operations handbook.docx ", { origin: { type: "upload" } }),
    listed("2", "Release 4.0", { origin: { type: "connector", connector_kind: "confluence" } }),
  ];
  assert.deepEqual(documentSuggestions(documents), [
    { key: "1", title: "Operations handbook.docx", query: "Operations handbook" },
    { key: "2", title: "Release 4.0", query: "Release 4.0" },
  ]);
  assert.deepEqual(documentSuggestions([]), [], "without documents nothing is suggested");
});

test("no suggestion for a document without a title or a stored version; never the same title twice; at most six", () => {
  const documents = [listed("1", "  "), listed("2", "Pending", { revision_count: 0 }), listed("3", "Guide"), listed("4", "Guide")];
  assert.deepEqual(documentSuggestions(documents).map((entry) => entry.key), ["3"]);
  const many = Array.from({ length: 9 }, (_, index) => listed(String(index), `Page ${index}`));
  assert.equal(documentSuggestions(many).length, SUGGESTION_LIMIT);
});

test("typing narrows the suggestions by title, whatever the case, before the limit applies", () => {
  const documents = [...Array.from({ length: 9 }, (_, index) => listed(String(index), `Page ${index}`)), listed("r", "Rollback Runbook")];
  assert.deepEqual(documentSuggestions(documents, " runBOOK ").map((entry) => entry.key), ["r"]);
  assert.deepEqual(documentSuggestions(documents, "nothing"), []);
});

test("sources: the ones needing attention first, at most six, each with its state, last sync and reason", () => {
  const failed = connector("broken", "jira", {}, { last_run: { state: "failed", reason: "source_unauthorized" } });
  const rows = startSources([connector("ok", "confluence"), failed], true, NOW);
  assert.deepEqual(rows.map((row) => [row.key, row.kind, row.state]), [["broken", "jira", "Needs attention"], ["ok", "confluence", "Up to date"]]);
  assert.match(rows[0].reason, /credential/);
  assert.equal(rows[1].at, Date.parse("2026-11-09T10:05:00Z"));
  const eight = Array.from({ length: 8 }, (_, index) => connector(`s${index}`, "confluence"));
  assert.equal(startSources(eight, true, NOW).length, START_SOURCE_LIMIT);
});
