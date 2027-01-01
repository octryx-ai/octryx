// Run: node --import ./tests/unit/register-ts.mjs --test tests/unit/knowledgeChangesMemory.test.mjs
//
// Changes compares only what the evidence states and never invents a count; Memory folds what is empty. Both follow
// the language at once and leave names, versions, statements and server reasons as they are.
import assert from "node:assert/strict";
import { afterEach, test } from "node:test";
import { createElement } from "react";
import { act, byTestId, text, tick } from "./settingsRenderHarness.mjs";
import { all, create, createAsync, noop } from "./adminGuardRenderers.mjs";
import { loadStubbed } from "./adminGuardStubLoader.mjs";
import { button } from "./adminGuardTreeReaders.mjs";
import * as i18n from "../../src/i18n/index.ts";
import {
  compareFact, kindTotals, targetWithoutSource, unlistedKinds,
} from "../../src/admin/components/workspaceKnowledge/changesModel.ts";

const PANELS = "admin/components/workspaceKnowledge";
const LOCALE = { "/i18n/index": i18n };
const inGerman = () => act(() => { i18n.setLocale("de"); });

afterEach(() => { act(() => { i18n.setLocale("en"); }); });

const fact = (relation, patch = {}) => ({ relation, fact: `${relation} statement`, subject: "OldName", object: "NewName", version: "4.0",
  citation: "Notes, rev 1", source_title: "Notes", source_url: null, section: null, ...patch });
const answer = (result, asked = {}) => ({ asked: { product: "demo", from: "3.5", to: "4.0", topic: "", changesOnly: true, ...asked },
  result: { state: "ok", versions: ["4.0"], episodes: 4, facts: [], ...result } });

function showResult(value, props = {}) {
  const { KnowledgeChangesResult } = loadStubbed(`${PANELS}/KnowledgeChangesResult.tsx`, [],
    { window: { location: { origin: "http://localhost" } } }, LOCALE);
  return create(createElement(KnowledgeChangesResult, { answer: value, busy: false, extractable: true, requested: false, onExtract: noop, ...props }));
}

test("a change is placed before or after only as far as its type defines it", () => {
  assert.deepEqual(compareFact(fact("RENAMED")), { before: { value: "OldName" }, after: { value: "NewName" } });
  assert.deepEqual(compareFact(fact("REMOVED")), { before: { value: "OldName" }, after: { note: "gone" } });
  assert.deepEqual(compareFact(fact("INTRODUCED")), { before: { note: "not_stated" }, after: { value: "OldName" } });
  assert.deepEqual(compareFact(fact("REQUIRES")), { before: { note: "not_stated" }, after: { value: "NewName" } });
  assert.deepEqual(compareFact(fact("MOVED_TO", { object: " " })), { before: { value: "OldName" }, after: { note: "not_stated" } });
  assert.equal(compareFact(fact("DESCRIBES")), null, "an untyped fact has no before and after");
});

test("totals are the server's range counts, never a page or topic count", () => {
  const facts = [fact("REMOVED")];
  const counted = answer({ facts, kind_counts: { REMOVED: 7, INTRODUCED: 2, RENAMED: 0 } });
  assert.equal(kindTotals(counted).total, 9);
  assert.deepEqual(unlistedKinds(counted), [{ relation: "INTRODUCED", count: 2 }]);
  assert.equal(kindTotals(answer({ facts })), null);
  assert.equal(kindTotals(answer({ facts, kind_counts: { REMOVED: 1 } }, { topic: "x" })), null);
  assert.equal(kindTotals(answer({ facts, kind_counts: {} })), null, "counts below what is shown are not usable");
});

test("a target counts as covered by itself or a patch of it", () => {
  assert.equal(targetWithoutSource(answer({ versions: ["3.6"] })), true);
  assert.equal(targetWithoutSource(answer({ versions: ["v4.0"] })), false);
  assert.equal(targetWithoutSource(answer({ versions: ["4.0.2"] })), false);
  assert.equal(targetWithoutSource(answer({ versions: [] })), false);
});

test("the result shows the comparison with its statement and says what is left out", () => {
  const view = showResult(answer({ facts: [fact("RENAMED"), fact("DESCRIBES", { version: null })], kind_counts: { RENAMED: 5, REMOVED: 3, DESCRIBES: 1 } }));
  const comparisons = byTestId(view, "change-comparison");
  assert.equal(comparisons.length, 1);
  assert.equal(text(comparisons[0]), "BeforeOldNameAfterNewName");
  assert.deepEqual(all(view, "h3").map(text), ["Renamed · 1 of 5", "DESCRIBES · 1"]);
  assert.match(text(view.root), /RENAMED statement/);
  assert.match(text(view.root), /Version not stated · DESCRIBES statement/);
  assert.match(text(byTestId(view, "changes-limit")[0]), /Only 2 of 9 facts are shown/);
  assert.match(text(byTestId(view, "changes-unlisted")[0]), /Removed 3/);
  act(() => view.unmount());
});

test("a full page without totals says there may be more and names no total", () => {
  const view = showResult(answer({ facts: Array.from({ length: 100 }, () => fact("REMOVED")) }));
  assert.match(text(byTestId(view, "changes-limit")[0]), /At most 100 facts are shown; there may be more/);
  act(() => view.unmount());
});

test("missing evidence and zero changes are different answers, and zero names its gaps", () => {
  const missing = showResult(answer({ state: "not_extracted", versions: ["4.0"], episodes: 0 }), { pendingRevisions: 2 });
  assert.match(text(missing.root), /Evidence is missing.*unknown what changed/);
  assert.equal(byTestId(missing, "changes-pending").length, 0);
  act(() => missing.unmount());
  const zero = showResult(answer({ versions: ["3.6"] }), { pendingRevisions: 2 });
  assert.match(text(zero.root), /Compared, nothing recorded.*No changes found for demo 3\.5 to 4\.0\. Evidence read: 4 extracted sections/);
  assert.match(text(byTestId(zero, "changes-target-missing")[0]), /No source carries version 4\.0 itself.*3\.6/);
  assert.match(text(byTestId(zero, "changes-pending")[0]), /2 revisions still being extracted.*may be incomplete/);
  act(() => zero.unmount());
});

test("Changes follows the language at once and keeps the entered filters and evidence", async () => {
  const api = { products: async () => ({ products: { demo: ["3.5", "4.0"] } }), graphStatus: async () => ({ episodes: 0, pending_revisions: 0 }),
    changes: async () => answer({ facts: [fact("REMOVED")] }).result };
  const { KnowledgeChangesPanel } = loadStubbed(`${PANELS}/KnowledgeChangesPanel.tsx`, [], {},
    { ...LOCALE, "/workspaceKnowledgeApi": { workspaceKnowledgeApi: api } });
  const view = await createAsync(createElement(KnowledgeChangesPanel, { workspaceId: "w1" }));
  assert.match(text(view.root), /Nothing has been extracted into the graph yet/);
  act(() => { all(view, "input")[3].props.onChange({ target: { value: "OldName" } }); });
  await act(async () => { all(view, "form")[0].props.onSubmit({ preventDefault: noop }); });
  await tick();
  assert.ok(button(view, "Show changes"));
  inGerman();
  assert.ok(button(view, "Änderungen anzeigen"));
  assert.deepEqual(all(view, "h3").map(text), ["Entfernt · 1"]);
  assert.match(text(byTestId(view, "change-comparison")[0]), /VorherOldNameNachherNicht mehr verfügbar/);
  assert.match(text(view.root), /REMOVED statement/, "the cited statement is not translated");
  assert.equal(all(view, "input")[3].props.value, "OldName");
  assert.doesNotMatch(text(view.root), /Show changes|Knowledge graph|Refresh|Before|After/);
  act(() => view.unmount());
});

const memory = (id, patch = {}) => ({ id, kind: "memory", scope: "workspace", class: "decision", author_class: "human_stated",
  state: "observed", product: null, text: `Text ${id}`, recorded_by: "Member", present_as: "from session of 2026-05-04 (unconfirmed)",
  session_id: "s1", session_link: "/chat?session_id=s1", supersedes_id: null, created_at: "2026-05-04T12:00:00Z", expires_at: null,
  state_changed_at: null, may_change: true, ...patch });

async function memoryPage(api, mayAuthor = true) {
  const list = async () => ({ workspace_id: "w1", may_author: mayAuthor, automatic_capture: false, items: [] });
  const window = { location: { search: "", href: "http://localhost/chat" }, history: { state: null, replaceState: noop }, confirm: () => true };
  const { KnowledgeMemoryPanel } = loadStubbed(`${PANELS}/KnowledgeMemoryPanel.tsx`, ["/KnowledgeFeedbackPanel"], { window },
    { ...LOCALE, "./memoryApi": { memoryApi: { list, ...api } } });
  return createAsync(createElement(KnowledgeMemoryPanel, { workspaceId: "w1" }));
}

test("an empty memory is one sentence, folded feedback and no table; the history stays reachable", async () => {
  const asked = [];
  const view = await memoryPage({ list: async (_, history) => {
    asked.push(history);
    return { workspace_id: "w1", may_author: true, automatic_capture: false, items: [] };
  } });
  assert.equal(all(view, "table").length, 0);
  assert.equal(byTestId(view, "memory-filter-state").length, 0);
  assert.equal(all(view, "stub:KnowledgeFeedbackPanel").length, 0);
  assert.match(text(byTestId(view, "memory-empty")[0]), /No current memories/, "without the history it does not claim there never was one");
  await act(async () => { byTestId(view, "memory-filter-history")[0].props.onChange({ target: { checked: true } }); });
  await tick();
  assert.deepEqual(asked, [false, true]);
  assert.match(text(byTestId(view, "memory-empty")[0]), /Nothing is remembered in this Workspace yet/);
  act(() => { byTestId(view, "memory-feedback")[0].props.onToggle({ currentTarget: { open: true } }); });
  assert.equal(all(view, "stub:KnowledgeFeedbackPanel").length, 1);
  act(() => view.unmount());
});

test("Memory follows the language at once, notices included, and keeps texts, names and unknown classes", async () => {
  const items = [memory("a"), memory("b", { class: "custom_class", state: "confirmed" })];
  const view = await memoryPage({ confirm: async () => ({}),
    list: async () => ({ workspace_id: "w1", may_author: false, automatic_capture: false, items }) }, false);
  assert.match(text(view.root), /From session of 4 May 2026 · Member/);
  await act(async () => { button(view, "Confirm").props.onClick(); });
  await tick();
  assert.match(text(view.root), /Confirmed\./);
  inGerman();
  const page = text(view.root);
  for (const part of ["Bestätigt.", "Unbestätigt", "Entscheidung", "custom_class", "Text a", "Member", "Aus Sitzung vom", "Korrigieren",
    "Erfordert die Rolle"]) assert.ok(page.includes(part), part);
  assert.doesNotMatch(page, /Confirm|Forget|Superseded|stated by a person|Capture memories/);
  await act(async () => { button(view, "Korrigieren").props.onClick(); });
  assert.match(text(byTestId(view, "memory-correction").find((node) => node.props.role === "dialog")), /Aktueller Text.*Text a.*Neuer Text/);
  act(() => view.unmount());
});

test("a failed load shows the server's reason unchanged with a translated retry", async () => {
  let fail = true;
  const view = await memoryPage({ list: async () => {
    if (fail) throw new Error("Upstream refused.");
    return { workspace_id: "w1", may_author: false, automatic_capture: false, items: [] };
  } });
  inGerman();
  assert.match(text(view.root), /Upstream refused\./);
  fail = false;
  await act(async () => { button(view, "Erneut versuchen").props.onClick(); });
  await tick();
  assert.equal(byTestId(view, "memory-empty").length, 1);
  act(() => view.unmount());
});
