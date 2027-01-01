// Run: node --import ./tests/unit/register-ts.mjs --test tests/unit/codeMap.test.mjs
import assert from "node:assert/strict";
import { test } from "node:test";

import { REV_A, REV_B, act, answer, buttonNamed, byTestId, click, crossRepositoryImpact, impact, loadCodeMap, mountCodeMap, node, repository,
  search, summary, transport, words } from "./codeMapSupport.mjs";

const REPOSITORIES = [repository("one"), repository("two", { revision: REV_B }),
  repository("bare", { state: "not_indexed", run_id: null, revision: null, revision_kind: null, counts: null, warnings: ["graph_not_indexed"] })];

async function open(repositories = REPOSITORIES) {
  const requests = transport();
  const { CodeMap, i18n } = loadCodeMap(requests.module);
  const page = await mountCodeMap(CodeMap, "w1");
  await answer(requests.lists[0], summary("w1", repositories));
  return { ...page, ...requests, i18n };
}

const checks = (view) => view.root.findAll((item) => item.type === "input" && item.props.type === "checkbox");
const mapNode = (view, name) => byTestId(view, "code-map-node").find((item) => words(item.findByType("strong")) === name);

test("every readable repository is in the scope at first; the request names scope, start and revision", async () => {
  const { view, impacts, close } = await open();
  assert.deepEqual(checks(view).map((item) => item.props.checked), [true, true, true]);
  const origins = view.root.findAllByType("select")[0].findAllByType("option").map((item) => item.props.value);
  assert.deepEqual(origins, ["one", "two"], "a repository without an index cannot be the start");
  assert.doesNotMatch(words(view.root), /987/, "no global totals");
  await search(view, "  api ");
  assert.equal(impacts[0].workspaceId, "w1");
  assert.deepEqual(impacts[0].selection, { repository_ids: ["one", "two", "bare"], repository_id: "one", revision: REV_A, query: "api" });
  await close();
});

test("only a valid submission moves focus to the result, without waiting for the response", async () => {
  const { view, resultFocusCount, impacts, close } = await open();
  await search(view, " ");
  assert.equal(resultFocusCount(), 0);
  await search(view, "api");
  assert.equal(resultFocusCount(), 1);
  await answer(impacts[0], impact("w1"));
  assert.equal(resultFocusCount(), 1);
  await close();
});

test("a selection over the request limit is named and not sent, never cut silently", async () => {
  const { view, impacts, close } = await open(Array.from({ length: 26 }, (_, index) => repository(`r${index}`)));
  assert.equal(checks(view).filter((item) => item.props.checked).length, 26);
  await search(view, "api");
  assert.equal(impacts.length, 0);
  assert.match(words(byTestId(view, "code-map-too-many")[0]), /at most 25 repositories\. Selected: 26\./);
  await act(async () => { checks(view)[25].props.onChange(); });
  await search(view, "api");
  assert.equal(impacts[0].selection.repository_ids.length, 25);
  assert.equal(byTestId(view, "code-map-too-many").length, 0);
  await close();
});

test("a file search sends a path, and an empty search sends nothing", async () => {
  const { view, impacts, close } = await open();
  await search(view, "   ");
  assert.equal(impacts.length, 0);
  await act(async () => { view.root.findAllByType("select")[1].props.onChange({ target: { value: "path" } }); });
  await search(view, "src/api.py");
  assert.equal(impacts[0].selection.path, "src/api.py");
  assert.equal("query" in impacts[0].selection, false);
  await answer(impacts[0], impact("w1", { status: "ready", affected_files: [] }));
  assert.match(words(byTestId(view, "code-map-verdict")[0]), /No other indexed file depends on src\/api.py/);
  await close();
});

test("the result says what is affected, why, with which evidence and which tests", async () => {
  const { view, impacts, close } = await open();
  await search(view, "api");
  await answer(impacts[0], crossRepositoryImpact("w1"));
  assert.match(words(byTestId(view, "code-map-verdict")[0]), /A change to api can affect 3 files in 2 repositories\./);
  assert.equal(byTestId(view, "code-map-node").length, 3);
  let why = words(byTestId(view, "code-map-chain")[0]);
  assert.match(why, /client consumes the API of api/);
  assert.match(why, /Partly verified/);
  assert.match(why, /Runtime usage is unknown/);
  assert.match(why, /src\/http\.py:7/);
  assert.match(why, /Another repository/);
  await click(mapNode(view, "handler"));
  why = words(byTestId(view, "code-map-chain")[0]);
  assert.match(why, /handler calls api/);
  assert.match(why, /Verified in code/);
  assert.match(why, /tests\/test_handler\.py:3/);
  await click(mapNode(view, "page"));
  assert.match(words(byTestId(view, "code-map-chain")[0]), /Evidence unknown/);
  await close();
});

test("arrow keys move the choice, with one Tab stop in the map", async () => {
  const { view, impacts, close } = await open();
  await search(view, "api");
  await answer(impacts[0], crossRepositoryImpact("w1"));
  const lane = view.root.findAll((item) => item.type === "div" && item.props.role === "group")[0];
  let prevented = 0;
  await act(async () => { lane.props.onKeyDown({ key: "ArrowRight", preventDefault: () => { prevented += 1; } }); });
  assert.equal(prevented, 1);
  assert.equal(mapNode(view, "page").props["aria-pressed"], true);
  assert.deepEqual(byTestId(view, "code-map-node").filter((item) => item.props.tabIndex === 0).length, 1);
  await close();
});

test("a scope or start change removes the result at once and a late answer never returns", async () => {
  const { view, impacts, close } = await open();
  await search(view, "api");
  await answer(impacts[0], crossRepositoryImpact("w1"));
  await act(async () => { checks(view)[0].props.onChange(); });
  assert.equal(byTestId(view, "code-map-verdict").length, 0);
  assert.equal(view.root.findAllByType("select")[0].props.value, "two");

  await search(view, "client");
  assert.deepEqual(impacts[1].selection.repository_ids, ["two", "bare"]);
  await act(async () => { view.root.findAllByType("select")[0].props.onChange({ target: { value: "two" } }); });
  assert.equal(impacts[1].signal.aborted, true);
  await answer(impacts[1], crossRepositoryImpact("w1", { repository_id: "two" }));
  assert.equal(byTestId(view, "code-map-verdict").length, 0);
  await close();
});

test("a new search hides the previous result while it is read", async () => {
  const { view, impacts, close } = await open();
  await search(view, "api");
  await answer(impacts[0], crossRepositoryImpact("w1"));
  await search(view, "other");
  assert.equal(byTestId(view, "code-map-verdict").length, 0);
  assert.match(words(view.root), /Reading the impact of other/);
  await close();
});

test("another Workspace starts empty, and its read replaces the old one", async () => {
  const { view, lists, impacts, show, close } = await open();
  await search(view, "api");
  await show("w2");
  assert.equal(impacts[0].signal.aborted, true);
  assert.doesNotMatch(words(view.root), /one-name/);
  assert.equal(lists[1].workspaceId, "w2");
  await answer(lists[1], summary("w1", REPOSITORIES));
  assert.match(words(view.root), /could not be loaded/, "an answer for another Workspace is not shown");
  await close();
});

test("the impact is followed into the other repository at its revision, and back", async () => {
  const { view, impacts, close } = await open();
  await search(view, "api");
  await answer(impacts[0], crossRepositoryImpact("w1"));
  await click(buttonNamed(view, "Follow the impact from client"));
  assert.deepEqual(impacts[1].selection, { repository_ids: ["one", "two", "bare"], repository_id: "two", revision: REV_B, node_id: "local-client" });
  assert.equal(view.root.findAllByType("select")[0].props.value, "two");
  await answer(impacts[1], impact("w1", { repository_id: "two", revision: REV_B }));
  await click(view.root.findByProps({ "aria-label": "Back to api" }));
  assert.equal(impacts[2].selection.query, "api");
  assert.equal(impacts[2].selection.repository_id, "one");
  assert.equal(view.root.findAllByProps({ "aria-label": "Back to api" }).length, 0);
  await close();
});

test("several matches ask for a choice, which is sent as an exact node", async () => {
  const { view, impacts, close } = await open();
  await search(view, "run");
  const candidates = ["n1", "n2"].map((id) => ({ ...node(id, "one"), id, name: "run", path: `src/${id}.py` }));
  await answer(impacts[0], impact("w1", { status: "needs_clarification", candidates }));
  const choices = view.root.findAll((item) => item.type === "button" && /src\/n\d\.py/.test(words(item)));
  assert.equal(choices.length, 2);
  await click(choices[1]);
  assert.equal(impacts[1].selection.node_id, "n2");
  await close();
});

test("an empty result is only called safe to read when it is complete", async () => {
  const { view, impacts, close } = await open();
  await search(view, "api");
  await answer(impacts[0], impact("w1", { status: "partial", contract_link_count: 0, warnings: [{ repository: "two", warning: "stale_graph" }], warning_count: 4 }));
  assert.match(words(byTestId(view, "code-map-verdict")[0]), /does not show that a change is safe/);
  const gaps = words(byTestId(view, "code-map-gaps")[0]);
  assert.match(gaps, /No verified contract connects/);
  assert.match(gaps, /two-name: The index is older than the code\./);
  assert.match(gaps, /1 of 4 warnings shown/);
  await search(view, "api");
  await answer(impacts[1], impact("w1"));
  assert.match(words(byTestId(view, "code-map-verdict")[0]), /Nothing in the indexed code depends on api\./);
  await close();
});

test("a moved revision asks for a reload, and a failed read can be repeated", async () => {
  const { view, lists, impacts, resultFocusCount, close } = await open();
  await search(view, "api");
  await act(async () => { impacts[0].reject(new Error("offline")); });
  assert.match(words(view.root), /It is unknown\./);
  const focused = resultFocusCount();
  await click(buttonNamed(view, "Try again"));
  assert.equal(resultFocusCount(), focused + 1, "the removed button hands its focus to the result");
  assert.deepEqual(impacts[1].selection, impacts[0].selection);
  await answer(impacts[1], impact("w1", { status: "revision_mismatch", revision: REV_B }));
  await click(buttonNamed(view, "Reload the code map"));
  assert.equal(lists.length, 2);
  assert.equal(byTestId(view, "code-map-verdict").length, 0);
  await close();
});

test("a language change updates the shown page and leaves names and paths alone", async () => {
  const { view, impacts, i18n, close } = await open();
  await search(view, "api");
  await answer(impacts[0], crossRepositoryImpact("w1"));
  await act(async () => { i18n.setLocale("de"); });
  const page = words(view.root);
  assert.match(page, /Eine Änderung an api kann 3 Dateien in 2 Repositories betreffen\./);
  assert.match(page, /client nutzt die API von api/);
  assert.match(page, /src\/http\.py:7/);
  assert.match(page, /one-name/);
  assert.doesNotMatch(page, /What is affected|Linked tests|Partly verified/);
  assert.equal(impacts.length, 1, "no new read");
  await close();
});

test("text from the code is shown as text, never as markup or a link", async () => {
  const { view, impacts, close } = await open();
  await search(view, "api");
  const hostile = "<img src=x onerror=alert(1)>";
  const data = crossRepositoryImpact("w1");
  data.nodes[1].name = hostile;
  await answer(impacts[0], data);
  assert.ok(mapNode(view, hostile));
  assert.equal(view.root.findAll((item) => item.type === "a" || item.type === "img" || item.props.dangerouslySetInnerHTML).length, 0);
  await close();
});

test("a review starts from the indexed side and asks across the selected repositories", async () => {
  const requests = transport();
  const { CodeMap } = loadCodeMap(requests.module);
  const { close } = await mountCodeMap(CodeMap, "w1", { repositoryId: "two",
    before: { revision: REV_B, path: "old.py" }, after: { revision: REV_A, path: "new.py" } });
  await answer(requests.lists[0], summary("w1", REPOSITORIES));
  assert.deepEqual(requests.impacts.map((call) => call.selection), [{
    repository_ids: ["one", "two", "bare"], repository_id: "two", revision: REV_B, path: "old.py",
  }]);
  await close();
  assert.equal(requests.impacts[0].signal.aborted, true);
});

test("a review with no matching revision gives no impact verdict and makes no impact request", async () => {
  const requests = transport();
  const { CodeMap } = loadCodeMap(requests.module);
  const { view, close } = await mountCodeMap(CodeMap, "w1", { repositoryId: "one",
    before: null, after: { revision: REV_B, path: "new.py" } });
  await answer(requests.lists[0], summary("w1", REPOSITORIES));
  assert.match(words(view.root), /No matching commit/);
  assert.equal(requests.impacts.length, 0);
  await close();
});

test("a result from another commit cannot be presented as the impact of the requested revision", async () => {
  const { view, impacts, close } = await open();
  await search(view, "api");
  await answer(impacts[0], impact("w1", { revision: REV_B }));
  assert.match(words(view.root), /It is unknown/);
  assert.equal(byTestId(view, "code-map-node").length, 0);
  await close();
});
