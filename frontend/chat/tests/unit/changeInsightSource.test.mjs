// Run: node --import ./tests/unit/register-ts.mjs --test tests/unit/changeInsightSource.test.mjs
import assert from "node:assert/strict";
import { test } from "node:test";

import { visibleChanges, wholeChange } from "../../src/chat/coding/changes/reviewScope.ts";
import { documentedReasons, readInsights } from "../../src/chat/coding/map/changeRationale.ts";
import { githubIssue, mergeInsights } from "../../src/chat/coding/map/insightSource.ts";
import { FILES_PER_REQUEST, loadChangeImpact } from "../../src/chat/coding/map/transport.ts";
import { REV_A, act, answer, byTestId, loadCodeMap, mountCodeMap, repository, summary, transport, words } from "./codeMapSupport.mjs";

const URL_12 = "https://github.com/acme/shop.api/issues/12";
const QUOTE = { kind: "cause", quote: "The page size was ignored.", line: 3 };
const FILE = { repository: "one", revision: REV_A, path: "src/api.py" };
const remote = { ...FILE, kind: "history", code: "change_at_revision", commit: REV_A, ticket: "#12", source_url: URL_12,
  work_item_title: "Fix paging", rationale: [QUOTE] };
const { source_url: _url, work_item_title: _title, rationale: _rationale, ...plain } = remote;
const second = { ...remote, ticket: "#13", source_url: "https://github.com/acme/shop.api/issues/13", work_item_title: "Keep order",
  rationale: [{ ...QUOTE, kind: "decision", quote: "Sort by id." }] };
const answerFor = (insights, files = [FILE]) => ({ workspace_id: "w", status: "ready", repositories: [repository("one")], affected_files: [],
  test_candidates: [], analyzed_files: files, limits_reached: [], insights });

const REFUSED = ["http://github.com/acme/shop/issues/12", "https://github.com.evil.test/acme/shop/issues/12", "https://evil.test/acme/shop/issues/12",
  "https://user:secret@github.com/acme/shop/issues/12", "https://github.com@evil.test/acme/shop/issues/12", "https://github.com:8443/acme/shop/issues/12",
  "https://www.github.com/acme/shop/issues/12", "https://GitHub.com/acme/shop/issues/12", "//github.com/acme/shop/issues/12", "javascript:alert(1)",
  `${URL_12}?token=x`, `${URL_12}#note`, `${URL_12}/`, `${URL_12}\n`, ` ${URL_12}`, "https://github.com/acme/shop/pull/12",
  "https://github.com/acme/../issues/12", "https://github.com/acme/%2e%2e/issues/12", "https://github.com/acme/shop/issues/0",
  "https://github.com/acme/shop/issues/012", "https://github.com/acme/shop/issues/x", "https://github.com\\acme/shop/issues/12", "", 12, {}];

test("only the canonical address of a GitHub issue is a source", () => {
  assert.deepEqual(githubIssue(remote), { url: URL_12, name: "acme/shop.api#12" });
  for (const url of REFUSED) assert.equal(githubIssue({ ...remote, source_url: url }), null, String(url));
  for (const patch of [{ ticket: null }, { ticket: " " }, { work_item_title: {} }, { work_item_id: "wi" }]) {
    assert.equal(githubIssue({ ...remote, ...patch }), null);
  }
});

test("a refused address takes title and quotes with it, and the leads are reported as incomplete", () => {
  for (const url of REFUSED) {
    const { insights: [item], insights_unavailable: incomplete } = readInsights(answerFor([{ ...remote, source_url: url }]));
    assert.deepEqual([item.source_url, item.work_item_title, item.rationale, item.ticket, incomplete], [undefined, undefined, undefined, "#12", true]);
  }
  const valid = readInsights(answerFor([remote, plain]));
  assert.deepEqual([valid.insights, valid.insights_unavailable], [[remote, plain], undefined]);
});

test("a linked work item takes precedence over the remote address", () => {
  const { insights, insights_unavailable: incomplete } = readInsights(answerFor([{ ...remote, work_item_id: "wi" }]));
  assert.deepEqual([insights[0].work_item_id, insights[0].source_url, insights[0].rationale, incomplete], ["wi", undefined, [QUOTE], undefined]);
  const [reason] = documentedReasons(insights);
  assert.deepEqual([reason.id, reason.issue], ["wi", null]);
});

test("repeated leads keep their source and every quote in any order, and other references stay apart", () => {
  const { rationale: _quotes, ...withoutQuotes } = remote;
  const later = { ...remote, rationale: [QUOTE, { ...QUOTE, line: 9 }] };
  assert.deepEqual(mergeInsights([remote, withoutQuotes, plain]), [remote]);
  assert.deepEqual(mergeInsights([plain, withoutQuotes, remote]), [remote]);
  assert.deepEqual(mergeInsights([remote, second, later]), [later, second]);
  const elsewhere = { ...remote, source_url: "https://github.com/acme/other/issues/12" };
  assert.deepEqual(mergeInsights([remote, elsewhere]), [remote, elsewhere]);
});

test("two references of one commit survive several batches with their quotes", async (t) => {
  let run = 0;
  t.mock.method(globalThis, "fetch", async (_address, init) => {
    run += 1;
    const strip = ({ rationale: _quotes, ...item }) => item;
    return Response.json(answerFor(run === 1 ? [remote, second] : [strip(second), strip(remote)], JSON.parse(init.body).files));
  });
  const files = Array.from({ length: FILES_PER_REQUEST + 1 }, (_, index) => ({ ...FILE, path: `f${index}.ts` }));
  const result = await loadChangeImpact("w", ["one"], files, new AbortController().signal);
  assert.equal(run, 2);
  assert.deepEqual([result.insights, result.insights_unavailable], [[remote, second], false]);
});

test("an issue is one documented reason, whatever its reference looks like", () => {
  const written = { ...remote, ticket: "Acme/shop.api#12", code: "earlier_change", source_url: URL_12.replace("acme", "Acme") };
  const reasons = documentedReasons([written, remote, second]);
  assert.deepEqual(reasons.map(({ issue, traces }) => [issue.name, traces.length]), [["acme/shop.api#12", 2], ["acme/shop.api#13", 1]]);
  assert.deepEqual(reasons[0].excerpts, [QUOTE]);
});

async function show(insights) {
  const requests = transport();
  const wholes = [];
  requests.module.loadArchitecture = () => new Promise(() => {});
  requests.module.loadChangeImpact = () => new Promise((resolve) => wholes.push({ resolve }));
  const { CodeMap, i18n } = loadCodeMap(requests.module);
  const view = { revision: "r1", complete: true, checkouts: [{ repository_id: "one", state: "available", base: null, head: REV_A,
    files: [{ old_path: FILE.path, new_path: FILE.path, withheld: null }] }] };
  const page = await mountCodeMap(CodeMap, "w", { repositoryId: "one", before: null, after: { revision: REV_A, path: FILE.path },
    changed: visibleChanges(view), whole: wholeChange(view), openMap: true });
  await answer(requests.lists[0], summary("w", [repository("one")]));
  await answer(wholes[0], answerFor(insights));
  return { ...page, i18n };
}

test("a GitHub issue is named as the source of the link and of each quote, in both languages", async () => {
  const { view, i18n, close } = await show([remote, second]);
  const reasons = () => byTestId(view, "change-reason");
  assert.equal(reasons().length, 2);
  const link = reasons()[0].findByType("a");
  assert.deepEqual([link.props.href, link.props.target, link.props.rel], [URL_12, "_blank", "noopener noreferrer"]);
  assert.equal(words(link), "Open GitHub issue: acme/shop.api#12 · Fix paging (opens in a new tab)");
  assert.match(words(reasons()[0]), /Cause · GitHub · Description, line 3/);
  assert.deepEqual(byTestId(view, "change-insight").map((row) => row.findByType("a").props.href), [URL_12, second.source_url]);
  await act(async () => { i18n.setLocale("de"); });
  assert.equal(words(reasons()[0].findByType("a")), "GitHub-Issue öffnen: acme/shop.api#12 · Fix paging (öffnet in einem neuen Tab)");
  assert.match(words(reasons()[0]), /Ursache · GitHub · Beschreibung, Zeile 3/);
  await act(async () => { i18n.setLocale("en"); });
  await close();
});

test("the view itself never links an unverified address and prefers the work item", async () => {
  const { view, close } = await show([{ ...remote, source_url: "https://evil.test/acme/shop/issues/12" },
    { ...second, work_item_id: "wi" }]);
  assert.equal(byTestId(view, "github-issue-link").length, 0);
  const links = view.root.findAllByType("a").map((item) => item.props.href);
  assert.ok(links.length > 0 && links.every((href) => href.startsWith("/chat?")));
  assert.equal(byTestId(view, "change-reason").length, 1);
  await close();
});
