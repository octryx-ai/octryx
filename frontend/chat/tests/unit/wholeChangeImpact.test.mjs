// Run: node --import ./tests/unit/register-ts.mjs --test tests/unit/wholeChangeImpact.test.mjs
import assert from "node:assert/strict";
import { test } from "node:test";

import { visibleChanges, wholeChange } from "../../src/chat/coding/changes/reviewScope.ts";
import { documentedReasons } from "../../src/chat/coding/map/changeRationale.ts";
import { buildImpactView } from "../../src/chat/coding/map/systemMapImpact.ts";
import { buildSystem } from "../../src/chat/coding/map/systemMapModel.ts";
import { FILES_PER_REQUEST, loadChangeImpact, MAX_REQUESTS } from "../../src/chat/coding/map/transport.ts";
import { coverageOf, indexedFiles, requestedFiles, reviewCoverage } from "../../src/chat/coding/map/wholeChangeImpact.ts";
import { REV_A, REV_B, repository } from "./codeMapSupport.mjs";

const REV_C = "c".repeat(40);
const repos = [repository("one"), repository("two", { revision: REV_B })];
const at = (repo, path, revision = REV_A) => ({ repository: repo, revision, path });
const modified = (path) => ({ old_path: path, new_path: path, withheld: null });
const checkout = (id, head, files, extra = {}) => ({ repository_id: id, state: "available", base: REV_C, head, files, ...extra });
const viewOf = (checkouts, extra = {}) => ({ revision: "r1", complete: true, checkouts, ...extra });
const answerFor = (files, extra = {}) => ({ workspace_id: "w", status: "ready", repositories: repos, affected_files: [], test_candidates: [],
  analyzed_files: files, limits_reached: [], ...extra });

test("only visible sides at the exact indexed commit of a selected repository are requested, once", () => {
  const whole = wholeChange(viewOf([
    checkout("one", REV_A, [modified("b.ts"), modified("a.ts"), { old_path: "old.ts", new_path: "new.ts" },
      { ...modified("secret.ts"), withheld: "restricted" }]),
    checkout("one", REV_A, [modified("a.ts")]),
    checkout("two", REV_A, [modified("other-commit.ts")]),
    checkout("two", REV_B, [modified("gone.ts")], { state: "unavailable" }),
  ]));
  assert.deepEqual(indexedFiles(whole, ["one", "two"], repos), [at("one", "a.ts"), at("one", "b.ts"), at("one", "new.ts")]);
  assert.deepEqual(indexedFiles(whole, ["one"], [repository("one", { revision: REV_C })]).map((file) => file.path), ["a.ts", "b.ts", "old.ts"]);
  assert.deepEqual(indexedFiles(whole, ["two"], repos), []);
  for (const extra of [{ revision_kind: "index_run" }, { run_id: null }]) {
    assert.deepEqual(indexedFiles(whole, ["one"], [repository("one", extra)]), []);
  }
  assert.ok(!JSON.stringify(whole).includes("secret.ts"));
  assert.equal(wholeChange(null), undefined);
});

test("every visible file has one outcome, and several checkouts of a file count as the worst", () => {
  const whole = wholeChange(viewOf([
    checkout("one", REV_A, [modified("a.ts"), modified("twice.ts"), modified("skipped.ts"), { old_path: "old.ts", new_path: "new.ts" }]),
    checkout("one", REV_B, [modified("twice.ts")]),
    checkout("one", null, [{ old_path: null, new_path: "no-key.ts" }], { base: null }),
    checkout("two", REV_B, [modified("c.ts")]),
  ], { repository_count: 4 }));
  const requested = indexedFiles(whole, ["one"], repos);
  const result = answerFor(requested.filter((file) => file.path !== "skipped.ts"));
  assert.deepEqual(coverageOf(whole, ["one"], requested, result),
    { files: 6, analyzed: 2, skipped: 1, notIndexed: 2, notSelected: 1, otherRepositories: 2 });
});

test("every selected path is requested once: at the indexed side, else at the head, and never at an unindexed base", () => {
  const whole = wholeChange(viewOf([
    checkout("one", REV_B, [modified("twice.ts"), modified("only-head.ts"), { old_path: "deleted.ts", new_path: null }]),
    checkout("one", REV_A, [modified("twice.ts"), { old_path: "old.ts", new_path: "new.ts" }]),
    checkout("one", null, [{ old_path: null, new_path: "no-key.ts" }], { base: null }),
    checkout("two", REV_A, [modified("client.ts")]),
  ]));
  const requested = (selected, repositories = repos) => requestedFiles(whole, selected, indexedFiles(whole, selected, repositories));
  assert.deepEqual(requested(["one", "two"]), [at("one", "new.ts"), at("one", "twice.ts"),
    at("one", "only-head.ts", REV_B), at("two", "client.ts")]);
  assert.deepEqual(requested(["two"]), [at("two", "client.ts")]);
  const unindexed = requested(["one"], [repository("one", { run_id: null, revision: null })]);
  assert.deepEqual(unindexed.map((file) => file.path).sort(), ["new.ts", "only-head.ts", "twice.ts"]);
  const atBase = requested(["one"], [repository("one", { revision: REV_C })]);
  assert.ok(atBase.some((file) => file.path === "deleted.ts" && file.revision === REV_C), "the exact, indexed base side stays");
});

test("files without an answer are named by reason, and a historical file never counts as analyzed", () => {
  const whole = wholeChange(viewOf([checkout("one", REV_A, [modified("a.ts"), modified("skipped.ts")]),
    checkout("one", REV_B, [modified("historical.ts")]), checkout("two", REV_B, [modified("c.ts")])]));
  const indexed = indexedFiles(whole, ["one"], repos);
  const { coverage, missing } = reviewCoverage(whole, ["one"], indexed, answerFor([at("one", "a.ts"), at("one", "historical.ts", REV_B)]));
  assert.deepEqual([coverage.analyzed, coverage.files], [1, 4]);
  assert.deepEqual(missing, { skipped: [{ repository: "one", path: "skipped.ts" }],
    notIndexed: [{ repository: "one", path: "historical.ts" }], notSelected: [{ repository: "two", path: "c.ts" }] });
});

function service(t, reply) {
  const bodies = [];
  t.mock.method(globalThis, "fetch", async (url, init) => {
    assert.equal(new URL(url, "https://example.test").pathname, "/api/v1/workspaces/w/repositories/code-graph/change-impact");
    assert.equal(init.method, "POST");
    const body = JSON.parse(init.body);
    bodies.push(body);
    return Response.json(reply(body, bodies.length));
  });
  return bodies;
}
const signal = () => new AbortController().signal;
const many = (count) => Array.from({ length: count }, (_, index) => at("one", `f${index}.ts`));

test("large changes are split, deduplicated and merged with the weakest status", async (t) => {
  const shared = at("two", "client.ts", REV_B);
  const bodies = service(t, ({ files }, run) => answerFor(files, { affected_files: [shared, files[0]], test_candidates: [shared],
    status: run === 1 ? "partial" : "ready", limits_reached: ["node_limit"] }));
  const files = many(FILES_PER_REQUEST + 1);
  const result = await loadChangeImpact("w", ["one", "two"], [...files, files[0]], signal());
  assert.deepEqual(bodies.map((body) => body.files.length), [FILES_PER_REQUEST, 1]);
  assert.deepEqual(bodies[0].repository_ids, ["one", "two"]);
  assert.deepEqual(result.affected_files, [shared, files[0], files.at(-1)]);
  assert.deepEqual([result.test_candidates.length, result.analyzed_files.length, result.repositories.length], [1, files.length, 2]);
  assert.deepEqual([result.status, result.limits_reached], ["partial", ["node_limit"]]);
});

test("the number of requests is bounded and an aborted read stops", async (t) => {
  const bodies = service(t, ({ files }) => answerFor(files));
  const limit = FILES_PER_REQUEST * MAX_REQUESTS;
  assert.equal((await loadChangeImpact("w", ["one"], many(limit + 1), signal()).catch((error) => error)).message, "Invalid change impact scope",
    "an answer with a repository outside the scope is refused");
  bodies.length = 0;
  assert.equal((await loadChangeImpact("w", ["one", "two"], many(limit + 1), signal())).analyzed_files.length, limit);
  assert.equal(bodies.length, MAX_REQUESTS);
  await assert.rejects(loadChangeImpact("w", ["one", "two"], many(1), AbortSignal.abort()));
  assert.equal(bodies.length, MAX_REQUESTS);
});

test("foreign or unrequested answers are refused", async (t) => {
  let patch = {};
  service(t, ({ files }) => answerFor(files, patch));
  for (patch of [{ workspace_id: "other" }, { status: "graph_not_indexed" }, { affected_files: [at("three", "x.ts")] },
    { test_candidates: [at("three", "x.ts")] }, { analyzed_files: [at("one", "never-asked.ts")] },
    { insights: [{ ...at("three", "x.ts"), kind: "history", code: "h" }] },
    { insights: [{ ...at("one", "f0.ts"), kind: "history", code: "h", related_repository: "three" }] }]) {
    await assert.rejects(loadChangeImpact("w", ["one", "two"], many(1), signal()), /scope/);
  }
});

test("insights of all batches are kept once, and a service without them still works", async (t) => {
  const shared = { ...at("two", "deploy.yaml", REV_B), kind: "check", code: "deployment_pin", related_repository: "one" };
  let insights = true;
  service(t, ({ files }) => answerFor(files, insights ? { insights: [shared, { ...files[0], kind: "history", code: "h", count: 2 }] } : {}));
  const files = many(FILES_PER_REQUEST + 1);
  const result = await loadChangeImpact("w", ["one", "two"], files, signal());
  assert.deepEqual(result.insights.map((item) => [item.kind, item.path]),
    [["check", "deploy.yaml"], ["history", files[0].path], ["history", files.at(-1).path]]);
  insights = false;
  assert.deepEqual((await loadChangeImpact("w", ["one", "two"], many(1), signal())).insights, []);
});

test("leads that are unavailable in one batch are unavailable for the whole change", async (t) => {
  let failing = 2;
  service(t, ({ files }, run) => answerFor(files, run === failing ? { insights_unavailable: true } : {}));
  const files = many(FILES_PER_REQUEST + 1);
  const result = await loadChangeImpact("w", ["one", "two"], files, signal());
  assert.deepEqual([result.insights_unavailable, result.status, result.analyzed_files.length], [true, "ready", files.length]);
  failing = 0;
  assert.equal((await loadChangeImpact("w", ["one", "two"], many(1), signal())).insights_unavailable, false);
});

const QUOTE = { kind: "cause", quote: "The page size was ignored.", line: 3 };
const named = { ...at("one", "f0.ts"), kind: "history", code: "change_at_revision", commit: REV_A, ticket: "T-7", work_item_id: "wi",
  work_item_title: "Fix paging" };

test("valid excerpts pass unchanged, and an absent or empty list means no excerpts", async (t) => {
  let rationale;
  service(t, ({ files }) => answerFor(files, { insights: [{ ...named, rationale }] }));
  const read = () => loadChangeImpact("w", ["one", "two"], many(1), signal());
  for (rationale of [[QUOTE], [{ ...QUOTE, quote: "😀".repeat(480) }, { ...QUOTE, kind: "problem" }]]) {
    const result = await read();
    assert.deepEqual([result.insights[0].rationale, result.insights_unavailable], [rationale, false]);
  }
  for (rationale of [undefined, null, []]) {
    const result = await read();
    assert.deepEqual([result.insights, result.insights_unavailable], [[named], false]);
  }
});

test("excerpts that break the contract are dropped and reported, and the rest of the answer stays", async (t) => {
  let insight;
  service(t, ({ files }) => answerFor(files, { insights: [insight] }));
  const read = () => loadChangeImpact("w", ["one", "two"], many(1), signal());
  for (const wrong of [null, "text", { ...QUOTE, kind: "guess" }, { ...QUOTE, quote: " " }, { ...QUOTE, quote: "x".repeat(481) },
    { ...QUOTE, line: 0 }, { ...QUOTE, line: 1.5 }, { ...QUOTE, line: "3" }]) {
    insight = { ...named, rationale: [wrong, QUOTE] };
    const result = await read();
    assert.deepEqual([result.insights[0].rationale, result.insights_unavailable, result.analyzed_files.length], [[QUOTE], true, 1]);
  }
  for (const patch of [{ rationale: "text" }, { kind: "decision" }, { ticket: null }, { work_item_id: "" }, { work_item_title: undefined }]) {
    insight = { ...named, rationale: [QUOTE], ...patch };
    const result = await read();
    assert.deepEqual([result.insights.length, result.insights[0].rationale, result.insights_unavailable], [1, undefined, true]);
  }
});

test("a work item is one documented reason, with the inspected commit before earlier changes", () => {
  const earlier = { ...named, code: "earlier_change", commit: REV_C, rationale: [QUOTE] };
  const other = { ...earlier, work_item_id: "old", ticket: "T-1", work_item_title: "Old work" };
  const exact = { ...named, rationale: [QUOTE, { ...QUOTE, line: 9 }] };
  const reasons = documentedReasons([other, earlier, exact, exact, { ...named, work_item_id: "none" }]);
  assert.deepEqual(reasons.map(({ id, exact: atCommit }) => [id, atCommit]), [["wi", true], ["old", false]]);
  assert.deepEqual(reasons[0].traces, [exact, earlier]);
  assert.deepEqual(reasons[0].excerpts.map(({ line }) => line), [3, 9]);
});

const graph = { workspace_id: "w", status: "ready", limits_reached: [], links: [], repositories: repos,
  files: [at("one", "a.ts"), at("one", "a.test.ts"), at("two", "a.ts", REV_B)].map((file) => ({ ...file, id: `${file.repository}:${file.path}` })) };

test("marks use exact keys, may include a changed file, and gaps never look complete", () => {
  const change = viewOf([checkout("one", REV_A, [modified("a.ts")])]);
  const full = { files: 1, analyzed: 1, skipped: 0, notIndexed: 0, notSelected: 0, otherRepositories: 0 };
  const result = answerFor([at("one", "a.ts")], { affected_files: [at("one", "a.ts")], test_candidates: [at("one", "a.test.ts")] });
  const show = (whole, extra = {}) => buildImpactView(buildSystem(graph), "w", { changed: visibleChanges(change), whole, ...extra });
  const ids = (located) => located.places.map((place) => place.file.id);
  const view = show({ coverage: full, result });
  assert.deepEqual([ids(view.found.changed), ids(view.found.affected), ids(view.found.test)], [["one:a.ts"], ["one:a.ts"], ["one:a.test.ts"]]);
  assert.deepEqual(view.inspection, { state: "shown", status: "ready" });

  assert.equal(show({ coverage: { ...full, files: 2, skipped: 1 }, result }).inspection.status, "partial");
  assert.equal(show({ coverage: full, result }, { incompleteDiff: true }).inspection.status, "partial");
  assert.equal(show({ coverage: full, result: { ...result, limits_reached: ["node_limit"] } }).inspection.status, "partial");
  for (const [whole, state] of [[{ coverage: full }, "none"], [{ coverage: { ...full, analyzed: 0, notIndexed: 1 }, result }, "none"],
[{ coverage: { ...full, analyzed: 0, skipped: 1 }, result }, "unavailable"],
    [{ coverage: full, result: { ...result, workspace_id: "other" } }, "stale"]]) {
    const unknown = show(whole);
    assert.equal(unknown.inspection.state, state);
    assert.deepEqual([unknown.found.affected, unknown.found.test], [undefined, undefined]);
  }
});
