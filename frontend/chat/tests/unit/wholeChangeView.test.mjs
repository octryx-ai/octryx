// Run: node --import ./tests/unit/register-ts.mjs --test tests/unit/wholeChangeView.test.mjs
import assert from "node:assert/strict";
import { test } from "node:test";
import { createElement } from "react";

import { visibleChanges, wholeChange } from "../../src/chat/coding/changes/reviewScope.ts";
import { REV_A, REV_B, act, answer, buttonNamed, byTestId, click, crossRepositoryImpact, loadCodeMap, mountCodeMap, repository, summary,
  transport, words } from "./codeMapSupport.mjs";

const REV_C = "c".repeat(40);
const repos = [repository("one"), repository("two", { revision: REV_B })];
const at = (repo, path, revision) => ({ repository: repo, revision, path });
const API = at("one", "src/api.py", REV_A);
const HANDLER = at("one", "src/handler.py", REV_A);
const CLIENT = at("two", "src/client.py", REV_B);
const PAGE = at("two", "src/page.py", REV_B);
const graph = { workspace_id: "w", status: "ready", limits_reached: [], links: [], repositories: repos,
  files: [API, HANDLER, CLIENT, PAGE].map((file) => ({ ...file, id: `${file.repository}:${file.path}` })) };
const checkout = (id, head, ...paths) => ({ repository_id: id, state: "available", base: REV_C, head,
  files: paths.map((path) => ({ old_path: path, new_path: path, withheld: null })) });
const reviewOf = (checkouts, { revision = "r1", ...extra } = {}) => {
  const view = { revision, complete: true, checkouts };
  return { repositoryId: "one", before: null, after: { revision: REV_A, path: API.path },
    changed: visibleChanges(view), whole: wholeChange(view), ...extra };
};
const both = [checkout("one", REV_A, API.path), checkout("two", REV_B, CLIENT.path)];
const combined = (files, extra = {}) => ({ workspace_id: "w", status: "ready", repositories: repos, affected_files: [CLIENT, PAGE, HANDLER],
  test_candidates: [HANDLER], analyzed_files: files, limits_reached: [], ...extra });

async function start(review, { repositories = repos, map = graph } = {}) {
  const requests = transport();
  const maps = [];
  const wholes = [];
  requests.module.loadArchitecture = (workspace, ids, signal) => new Promise((resolve) => maps.push({ ids, signal, resolve }));
  requests.module.loadChangeImpact = (workspace, ids, files, signal) =>
    new Promise((resolve, reject) => wholes.push({ workspace, ids, files, signal, resolve, reject }));
  const { CodeMap, i18n } = loadCodeMap(requests.module);
  const page = await mountCodeMap(CodeMap, "w", review);
  await answer(requests.lists[0], summary("w", repositories));
  if (!review?.openMap) {
    assert.equal(wholes.length, 0, "nothing is read before the map is opened");
    await click(buttonNamed(page.view, "System map"));
  }
  await answer(maps[0], map);
  const update = (next) => act(async () => { page.view.update(createElement(CodeMap, { workspaceId: "w", review: next })); });
  const overlay = () => page.view.root.findAll((item) => item.props.graph && item.props.onInspect)[0].props.overlay;
  return { ...page, ...requests, maps, wholes, i18n, update, overlay, page: () => words(page.view.root) };
}

test("a review starts with the whole change and switches to the current file and back without new requests", async () => {
  const { view, wholes, impacts, overlay, page, close } = await start(reviewOf(both));
  assert.deepEqual([wholes[0].workspace, wholes[0].ids, wholes[0].files], ["w", ["one", "two"], [API, CLIENT]]);
  assert.equal(buttonNamed(view, "Whole change").props["aria-selected"], true);
  assert.match(page(), /Reading the impact/);
  assert.doesNotMatch(page(), /files analyzed|Starting from the file/);
  await answer(wholes[0], combined([API, CLIENT]));
  assert.match(page(), /May be affected 3/);
  assert.match(page(), /Test candidates 1/);
  assert.match(page(), /Visible changed files analyzed: 2 of 2/);
  assert.match(page(), /Complete for the indexed code/);

  const single = crossRepositoryImpact("w");
  await answer(impacts[0], single);
  assert.equal(overlay().impact, undefined);
  await click(buttonNamed(view, "Current file"));
  assert.equal(overlay().impact, single);
  assert.equal(overlay().whole, undefined);
  assert.match(page(), /Starting from the file after the change/);
  await click(buttonNamed(view, "Whole change"));
  assert.match(page(), /Impact and tests for the whole change/);
  assert.deepEqual([wholes.length, impacts.length], [1, 1]);
  await close();
});

test("outside a review there is no whole change", async () => {
  const { view, wholes, overlay, close } = await start();
  assert.equal(buttonNamed(view, "Whole change"), undefined);
  assert.equal(overlay(), undefined);
  assert.equal(wholes.length, 0);
  await close();
});

test("a new diff revision aborts the old read and ignores its late answer; an equal one keeps the result", async () => {
  const { wholes, update, overlay, page, close } = await start(reviewOf(both));
  await update(reviewOf(both, { revision: "r2" }));
  assert.equal(wholes[0].signal.aborted, true);
  await answer(wholes[0], combined([API, CLIENT]));
  assert.equal(overlay().pending, true);
  await answer(wholes[1], combined([API, CLIENT], { affected_files: [] }));
  assert.match(page(), /May be affected 0/);
  await update(reviewOf(both, { revision: "r2" }));
  assert.equal(wholes.length, 2);
  assert.equal(overlay().pending, false);
  await close();
});

test("a scope change reads again and reports the files outside the selection", async () => {
  const { view, maps, wholes, page, close } = await start(reviewOf(both));
  await act(async () => view.root.findAllByProps({ type: "checkbox" })[0].props.onChange());
  assert.equal(wholes[0].signal.aborted, true);
  assert.deepEqual([wholes[1].ids, wholes[1].files], [["two"], [CLIENT]]);
  await answer(maps[1], { ...graph, repositories: [repos[1]], files: graph.files.filter((file) => file.repository === "two") });
  await answer(wholes[1], combined([CLIENT], { repositories: [repos[1]], affected_files: [PAGE], test_candidates: [] }));
  assert.match(page(), /Visible changed files analyzed: 1 of 2/);
  assert.match(page(), /Outside the selected repositories: 1/);
  assert.match(page(), /Partial result/);
  await close();
});

test("a failed read is unknown and can be repeated", async () => {
  const { view, wholes, page, close } = await start(reviewOf(both));
  await act(async () => wholes[0].reject(new Error("offline")));
  assert.match(page(), /whole change is not available/);
  assert.doesNotMatch(page(), /May be affected|files analyzed/);
  await click(buttonNamed(view, "Try again"));
  assert.match(page(), /Reading the impact/);
  await answer(wholes[1], combined([API, CLIENT]));
  assert.match(page(), /May be affected 3/);
  await close();
});

test("an answer from another index revision is not drawn", async () => {
  const { wholes, overlay, page, close } = await start(reviewOf(both));
  await answer(wholes[0], combined([API, CLIENT], { repositories: [repos[0], { ...repos[1], revision: REV_A }] }));
  assert.equal(overlay().whole.result, undefined);
  assert.match(page(), /index changed since this inspection/);
  assert.doesNotMatch(page(), /May be affected/);
  await close();
});

test("the other files stay reachable when the current file has no indexed commit", async () => {
  const review = reviewOf([checkout("one", REV_C, API.path), both[1]], { after: { revision: REV_C, path: API.path } });
  const { wholes, impacts, page, close } = await start(review);
  assert.match(page(), /No matching commit is indexed for this file/);
  assert.deepEqual(wholes[0].files, [CLIENT, at("one", API.path, REV_C)], "history is asked about the unmatched file");
  assert.equal(impacts.length, 0);
  await answer(wholes[0], combined([CLIENT]));
  assert.match(page(), /No index for this commit: 1/);
  assert.match(page(), /Visible changed files analyzed: 1 of 2/);
  await close();
});

const OTHER = at("one", "src/other.py", REV_C);
const LEADS = [
  { ...OTHER, kind: "history", code: "changed_together", related_repository: "two", related_path: "src/page.py", commit: "abc1234",
    ticket: "T-7", subject: "Fix paging", count: 3 },
  { ...OTHER, kind: "check", code: "sql_index" },
];

test("without any indexed changed file the impact is unknown, but the leads are shown", async () => {
  const { view, wholes, page, close } = await start(reviewOf([checkout("one", REV_C, OTHER.path)]));
  assert.deepEqual(wholes[0].files, [OTHER]);
  await answer(wholes[0], combined([], { status: "partial", affected_files: [], test_candidates: [], insights: LEADS }));
  assert.match(page(), /No visible changed file matches an indexed commit/);
  assert.match(page(), /Visible changed files analyzed: 0 of 1/);
  assert.match(words(byTestId(view, "missing-file")[0]), /one-name · src\/other\.py/);
  assert.doesNotMatch(page(), /May be affected|Test candidates/);
  assert.equal(byTestId(view, "change-insights")[0].props.open, true);
  const lead = words(byTestId(view, "change-leads")[0]);
  for (const part of [/From the history/, /two-name · src\/page\.py/, /Commit: abc1234/, /Ticket: T-7/, /Subject: Fix paging/, /Count: 3/]) {
    assert.match(lead, part);
  }
  const checks = words(byTestId(view, "change-checks")[0]);
  assert.match(checks, /Suggested checks/);
  assert.match(checks, /not test files that were found/);
  assert.match(checks, /Check the database indexes/);
  assert.doesNotMatch(checks, /From the history/);
  await close();
});

test("leads need neither an index nor a map, and they belong to the whole change only", async () => {
  const bare = repos.map((item) => ({ ...item, state: "not_indexed", run_id: null, revision: null, revision_kind: null }));
  const review = reviewOf([checkout("one", REV_C, OTHER.path)], { openMap: true, after: { revision: REV_C, path: OTHER.path } });
  const { view, wholes, page, close } = await start(review, { repositories: bare, map: { ...graph, repositories: bare, files: [] } });
  assert.deepEqual(wholes[0].files, [OTHER]);
  assert.match(page(), /Reading the impact/);
  await answer(wholes[0], combined([], { status: "partial", repositories: bare, affected_files: [], test_candidates: [], insights: LEADS }));
  assert.match(page(), /No indexed files in this selection/);
  assert.match(page(), /The impact of the whole change is unknown/);
  assert.match(page(), /No index for this commit: 1/);
  assert.equal(byTestId(view, "change-insight").length, 2);
  await click(buttonNamed(view, "Current file"));
  assert.equal(byTestId(view, "change-insight").length, 0);
  await close();
});

test("leads next to a graph result change no count and speak German", async () => {
  const { view, wholes, i18n, page, close } = await start(reviewOf(both));
  await answer(wholes[0], combined([API, CLIENT], { insights: [{ ...API, kind: "check", code: "regression" }, { ...API, kind: "protected", code: "p" },
    { ...API, kind: "check", code: "new_code" }] }));
  assert.match(page(), /May be affected 3/);
  assert.match(page(), /Test candidates 1/);
  assert.match(page(), /Suggested check \(new_code\)/);
  assert.equal(byTestId(view, "change-insights")[0].props.open, false);
  await act(async () => { i18n.setLocale("de"); });
  assert.match(page(), /Vorgeschlagene Prüfungen: 2/);
  assert.match(page(), /Auf Regressionen prüfen/);
  assert.match(page(), /Geschützte Konfiguration · Werte verborgen/);
  await act(async () => { i18n.setLocale("en"); });
  await close();
});

test("current, earlier and missing history read differently, and missing history is no lead", async () => {
  const { view, wholes, i18n, page, close } = await start(reviewOf(both));
  const row = (kind, code, extra = {}) => ({ ...API, kind, code, ...extra });
  await answer(wholes[0], combined([API, CLIENT], { insights: [
    row("history", "change_at_revision"), row("history", "earlier_change"),
    row("decision", "rationale_at_revision"), row("decision", "earlier_rationale"),
    row("history", "history_unavailable", { count: 2 }), row("history", "history_limit"), row("history", "linked_history_limit"),
  ] }));
  assert.match(page(), /History and rules: 4/);
  const leads = () => words(byTestId(view, "change-leads")[0]);
  const gaps = () => words(byTestId(view, "change-history-gaps")[0]);
  for (const part of [/Change in this commit/, /Earlier change to this file/, /Reason stated in this commit/, /Reason stated in an earlier change/]) {
    assert.match(leads(), part);
  }
  assert.doesNotMatch(leads(), /History unavailable|History not read/);
  for (const part of [/History unavailable/, /Affected entries: 2/, /not read for all files/, /not read for all linked commits/]) {
    assert.match(gaps(), part);
  }
  await act(async () => { i18n.setLocale("de"); });
  assert.match(leads(), /Frühere Änderung an dieser Datei/);
  assert.match(gaps(), /Historie nicht verfügbar/);
  await act(async () => { i18n.setLocale("en"); });
  await close();
});

test("unavailable leads are a warning next to the graph result, for the whole change only", async () => {
  const { view, wholes, i18n, page, close } = await start(reviewOf(both));
  await answer(wholes[0], combined([API, CLIENT], { insights: [], insights_unavailable: true }));
  const warning = () => byTestId(view, "change-insights-unavailable");
  assert.match(words(warning()[0]), /could not be fully loaded/);
  assert.equal(byTestId(view, "change-insights").length, 0);
  assert.match(page(), /May be affected 3/);
  await act(async () => { i18n.setLocale("de"); });
  assert.match(words(warning()[0]), /konnten nicht vollständig geladen werden/);
  await act(async () => { i18n.setLocale("en"); });
  await click(buttonNamed(view, "Current file"));
  assert.equal(warning().length, 0);
  await click(buttonNamed(view, "Whole change"));
  assert.equal(warning().length, 1);
  assert.equal(wholes.length, 1);
  await close();
});

test("a work item link names its action and the inspected workspace", async () => {
  const { view, wholes, close } = await start(reviewOf(both));
  await answer(wholes[0], combined([API, CLIENT], { insights: [
    { ...API, kind: "history", code: "change_at_revision", ticket: "T-7", work_item_id: "wi 1", work_item_title: "Fix paging" }] }));
  const link = byTestId(view, "change-insight")[0].findByType("a");
  assert.equal(words(link), "Open work item: Fix paging");
  const params = new URL(link.props.href, "https://example.test").searchParams;
  assert.deepEqual(Object.fromEntries(params), { area: "work", work_item_id: "wi 1", work_item_view: "page", workspace_id: "w" });
  await close();
});

test("documented reasons come before the leads, once per work item, with quote, line, source and trace", async () => {
  const { view, wholes, i18n, page, close } = await start(reviewOf(both));
  const quote = "Clients lose rows.\n  Paging ignores the size.";
  const item = { kind: "history", ticket: "T-7", work_item_id: "wi 1", work_item_title: "Fix paging", rationale: [{ kind: "problem", quote, line: 4 }] };
  const old = { ...item, ticket: "T-1", work_item_id: "wi 0", work_item_title: "Add paging", rationale: [{ kind: "decision", quote: "Use cursors.", line: 1 }] };
  await answer(wholes[0], combined([API, CLIENT], { insights: [
    { ...API, ...old, code: "earlier_change", commit: REV_C },
    { ...CLIENT, ...item, rationale: undefined, code: "earlier_change", commit: REV_C },
    { ...API, ...item, code: "change_at_revision", commit: REV_A },
  ] }));
  const shown = page();
  assert.ok(shown.indexOf("Documented why: 2") >= 0 && shown.indexOf("Documented why: 2") < shown.indexOf("History and rules: 3"));
  assert.equal(byTestId(view, "change-reasons")[0].props.open, true);

  const [exact, earlier, ...rest] = byTestId(view, "change-reason");
  assert.equal(rest.length, 0);
  assert.match(words(exact), /Named in this commit · T-7/);
  assert.match(words(exact), /Problem · Description, line 4/);
  assert.deepEqual(exact.findAllByType("blockquote").map(words), [quote]);
  const link = exact.findByType("a");
  assert.equal(words(link), "Open work item: Fix paging");
  assert.equal(new URL(link.props.href, "https://example.test").searchParams.get("work_item_id"), "wi 1");
  const traces = exact.findAll((node) => node.props["data-testid"] === "change-reason-trace").map(words);
  assert.match(traces[0], /^Change in this commit: one-name · src\/api\.py · a{12}$/);
  assert.match(traces[1], /^Earlier change to this file: two-name · src\/client\.py · c{12} · File inspected at b{12}$/);

  assert.match(words(earlier), /Earlier context · T-1/);
  assert.doesNotMatch(words(earlier), /this commit/);
  await act(async () => { i18n.setLocale("de"); });
  assert.match(page(), /Dokumentierte Gründe: 2/);
  assert.match(words(byTestId(view, "change-reason")[1]), /Früherer Kontext · T-1.*Entscheidung · Beschreibung, Zeile 1/);
  await act(async () => { i18n.setLocale("en"); });
  await close();
});

test("without excerpts no documented reason is shown", async () => {
  const { view, wholes, page, close } = await start(reviewOf(both));
  await answer(wholes[0], combined([API, CLIENT], { insights: [
    { ...API, kind: "history", code: "change_at_revision", commit: REV_A, ticket: "T-7", work_item_id: "wi 1", work_item_title: "Fix paging" }] }));
  assert.equal(byTestId(view, "change-reasons").length, 0);
  assert.doesNotMatch(page(), /Documented why/);
  assert.match(page(), /History and rules: 1/);
  await close();
});

test("the whole change speaks German", async () => {
  const { view, wholes, i18n, page, close } = await start(reviewOf(both));
  await answer(wholes[0], combined([API]));
  await act(async () => { i18n.setLocale("de"); });
  assert.ok(buttonNamed(view, "Gesamte Änderung") && buttonNamed(view, "Aktuelle Datei"));
  assert.match(page(), /Sichtbare geänderte Dateien analysiert: 1 von 2/);
  assert.match(page(), /Nicht analysiert: 1/);
  await act(async () => { i18n.setLocale("en"); });
  await close();
});

test("the change entry opens the combined map directly and reads a single file only on demand", async () => {
  const { view, wholes, impacts, overlay, close } = await start(reviewOf(both, { openMap: true }));
  assert.equal(wholes.length, 1);
  assert.equal(impacts.length, 0);
  await answer(wholes[0], combined([API, CLIENT]));
  assert.equal(overlay().whole.coverage.analyzed, 2);
  await click(buttonNamed(view, "Current file"));
  assert.equal(impacts.length, 1);
  await answer(impacts[0], crossRepositoryImpact("w"));
  await click(buttonNamed(view, "Whole change"));
  assert.equal(wholes.length, 1);
  await close();
});

test("a run with an omitted repository never claims complete change coverage", async () => {
  const review = reviewOf(both);
  review.whole.otherRepositories = 1;
  const { wholes, page, close } = await start(review);
  await answer(wholes[0], combined([API, CLIENT]));
  assert.match(page(), /Partial result/);
  assert.doesNotMatch(page(), /Complete for the indexed code/);
  await close();
});

test("selecting another file keeps scope and batch results and replaces the active file read", async () => {
  const { view, maps, wholes, impacts, lists, update, close } = await start(reviewOf(both, { openMap: true }));
  await answer(wholes[0], combined([API, CLIENT]));
  await click(buttonNamed(view, "Current file"));
  await update(reviewOf(both, { openMap: true, repositoryId: "two", after: { path: CLIENT.path, revision: REV_B } }));
  assert.equal(impacts[0].signal.aborted, true);
  assert.equal(impacts[1].selection.path, CLIENT.path);
  assert.equal(buttonNamed(view, "Current file").props["aria-selected"], true);
  assert.deepEqual([lists.length, maps.length, wholes.length], [1, 1, 1]);
  await close();
});
