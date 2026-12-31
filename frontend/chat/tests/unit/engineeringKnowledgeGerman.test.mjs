// Run: node --import ./tests/unit/register-ts.mjs --test tests/unit/engineeringKnowledgeGerman.test.mjs
//
// The Engineering Knowledge tabs in German: an open page follows a language change; names, versions and codes without
// a German word stay as recorded.
import assert from "node:assert/strict";
import { test } from "node:test";

import { act, load, noop, render, text } from "./renderGuardHarness.mjs";

const PANELS = "admin/components";
const ofType = (view, type) => view.root.findAll((node) => node.type === type);

async function mountGerman(file, name, props, stubs = {}) {
  const i18n = load("i18n/index.ts");
  const view = await render(load(`${PANELS}/${file}.tsx`, { index: i18n, ...stubs })[name], props);
  const english = text(view.root);
  act(() => i18n.setLocale("de"));
  return { view, english };
}

test("codes read in German where there is a word; English shows the code", () => {
  const { codeText } = load(`${PANELS}/engineeringKnowledgeCodeText.ts`);
  assert.equal(codeText("en", "pending_review"), "pending_review");
  assert.equal(codeText("de", "pending_review"), "Prüfung ausstehend");
  assert.equal(codeText("de", "gold"), "gold");
  assert.equal(codeText("de", "constructor"), "constructor");
});

test("builder runs: count, action, version fields and empty state", async () => {
  const empty = { source: "", target: "" };
  const { view, english } = await mountGerman("EngineeringKnowledgeBuildRunsSection", "BuildRunsSection", {
    runs: [], busy: false, onCreateRun: noop, versions: { java: { source: "21", target: "25" }, spring_boot: empty, python: empty },
    setVersions: noop, allowNetwork: false, setAllowNetwork: noop, error: null });
  assert.match(english, /Builder Runs0 runs.*Run Builder.*No builder runs yet\./);
  assert.match(text(view.root), /Erstellungsläufe0 Läufe.*Erstellung starten.*Noch keine Erstellungsläufe\./);
  assert.equal(ofType(view, "input")[0].props["aria-label"], "Java: Ausgangsversion");
  act(() => view.unmount());
});

test("review: filters, the fact row and its actions; the fact's own words stay", async () => {
  const node = { id: "n-1", node_type: "package", node_key: "pkg:requests", display_name: "requests", summary: "HTTP client",
    status: "active", scope_type: "platform", trust_level: "silver", classification: "internal", properties: {}, source_refs: [] };
  const payload = { items: [node], total: 1, stats: { status_counts: { active: 1 }, trust_counts: { silver: 1 } } };
  const { view, english } = await mountGerman("AdminEngineeringKnowledgeReviewPanel", "AdminEngineeringKnowledgeReviewPanel", {},
    { adminPanelHelpers: { readJson: async () => payload } });
  assert.match(english, /Review queue/);
  const shown = text(view.root);
  for (const part of ["Prüfliste", "Gesamt 1", "aktiv: 1", "Auf Gold hochstufen", "HTTP client", "pkg:requests"]) {
    assert.ok(shown.includes(part), part);
  }
  assert.doesNotMatch(shown, /Promote|Reject|Search|No source refs/);
  act(() => view.unmount());
});

test("federation: an empty panel is German throughout", async () => {
  const payload = { summary: { feed_count: 0, package_count: 0, pending_review_count: 0, failed_sync_count: 0 },
    operations: { failed_import_count: 0, signature_failure_count: 0, policy_blocked_count: 0, usage_events: [] },
    feeds: [], packages: [], sync_runs: [] };
  const { view, english } = await mountGerman("AdminEngineeringKnowledgeFederationPanel", "AdminEngineeringKnowledgeFederationPanel", {},
    { adminPanelHelpers: { readJson: async () => payload } });
  assert.match(english, /No federation feeds registered\./);
  const shown = text(view.root);
  for (const part of ["Neu laden", "Feed registrieren", "Export prüfen", "Noch keine Feeds registriert.", "Noch keine Abgleiche aufgezeichnet."]) {
    assert.ok(shown.includes(part), part);
  }
  assert.doesNotMatch(shown, /Reload|Create feed|No sync|Preview/);
  act(() => view.unmount());
});
