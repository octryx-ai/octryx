import assert from "node:assert/strict";
import { test } from "node:test";
import { loadArchitecture } from "../../src/chat/coding/map/transport.ts";
import { visibleChanges } from "../../src/chat/coding/changes/reviewScope.ts";
import { REV_A, REV_B, act, answer, buttonNamed, click, crossRepositoryImpact, impact, loadCodeMap, mountCodeMap, repository,
  summary, transport, words } from "./codeMapSupport.mjs";

const repos = [repository("one"), repository("two", { revision: REV_B })];
const files = repos.map(({ id, revision }) => ({ id: id + "-file", repository: id, revision, path: "src/index.ts" }));
const result = { workspace_id: "w", status: "ready", limits_reached: [], repositories: repos, files, links: [] };

test("system map requires exact workspace, repository, revision and link endpoints", async (t) => {
  const signal = new AbortController().signal;
  const call = () => loadArchitecture("w", ["one", "two"], signal);
  let data = result;
  t.mock.method(globalThis, "fetch", async (url, init) => {
    const request = new URL(url, "https://example.test");
    assert.equal(request.pathname, "/api/v1/workspaces/w/repositories/code-graph/architecture");
    assert.deepEqual(request.searchParams.getAll("repository_ids"), ["one", "two"]);
    assert.equal(init.signal, signal);
    return Response.json(data);
  });
  assert.deepEqual((await call()).files, files);
  for (const patch of [{ workspace_id: "elsewhere" }, { repositories: [repos[0]] },
    { files: [{ ...files[0], revision: REV_B }] }, { files: [files[0], files[0]] },
    { links: [{ source: files[0].id, target: "other" }] }]) {
    data = { ...result, ...patch };
    await assert.rejects(call(), /scope/);
  }
});

async function start(review) {
  const requests = transport();
  const maps = [];
  requests.module.loadArchitecture = (workspace, ids, signal) =>
    new Promise((resolve) => maps.push({ workspace, ids, signal, resolve }));
  const { CodeMap } = loadCodeMap(requests.module);
  const page = await mountCodeMap(CodeMap, "w", review);
  await answer(requests.lists[0], summary("w", repos));
  assert.equal(maps.length, 0);
  await click(buttonNamed(page.view, "System map"));
  return { ...page, maps, ...requests };
}

test("the overview rejects a newer index until the user reloads", async () => {
  const { view, maps, close } = await start();
  await answer(maps[0], { ...result, repositories: [repos[0], { ...repos[1], revision: REV_A }] });
  assert.match(words(view.root), /index changed/i);
  await close();
});

test("scope changes abort the map and a late response does not replace the new selection", async () => {
  const { view, maps, show, close } = await start();
  await act(async () => view.root.findAllByProps({ type: "checkbox" })[0].props.onChange());
  assert.equal(maps[0].signal.aborted, true);
  assert.deepEqual(maps[1].ids, ["two"]);
  await answer(maps[0], result);
  assert.match(words(view.root), /Loading system map/);
  await show("next");
  assert.equal(maps[1].signal.aborted, true);
  await close();
});

test("choosing the first repository keeps the picker open for further choices", async () => {
  const { view, maps, close } = await start();
  await click(buttonNamed(view, "Select none"));
  const picker = () => view.root.findByProps({ className: "code-map__button code-map__picker" });
  assert.equal(picker().props["aria-expanded"], true);
  await act(async () => view.root.findAllByProps({ type: "checkbox" })[0].props.onChange());
  assert.equal(picker().props["aria-expanded"], true);
  await answer(maps.at(-1), { ...result, repositories: [repos[0]], files: [files[0]], status: "partial", limits_reached: ["node_limit"] });
  assert.match(words(view.root), /Map limited/);
  assert.doesNotMatch(words(view.root), /fewer repositories/i);
  await close();
});

const changedFile = (path) => ({ old_path: path, new_path: path, withheld: false });
const reviewed = () => ({
  repositoryId: "one", before: null, after: { revision: REV_A, path: "src/api.py" },
  changed: visibleChanges({ checkouts: [
    { state: "available", repository_id: "one", base: "c".repeat(40), head: REV_A, files: [changedFile("src/api.py")] },
    { state: "available", repository_id: "two", base: "c".repeat(40), head: REV_B, files: [changedFile("src/client.py")] },
  ] }),
});
const placed = [["one", REV_A, "src/api.py"], ["one", REV_A, "src/handler.py"], ["one", REV_A, "tests/test_handler.py"],
  ["two", REV_B, "src/client.py"], ["two", REV_B, "src/page.py"]]
  .map(([repo, revision, path]) => ({ id: `${repo}:${path}`, repository: repo, revision, path }));
const system = { ...result, files: placed };
const systemMap = (view) => view.root.findAll((item) => item.props.graph && item.props.onInspect)[0];
const overlayOf = (view) => systemMap(view).props.overlay;

test("a review shows its whole diff and only the current inspection on the map, without extra requests", async () => {
  const review = reviewed();
  const { view, maps, impacts, close } = await start(review);
  await answer(maps[0], system);
  assert.equal(overlayOf(view).changed, review.changed);
  assert.equal(overlayOf(view).pending, true);
  assert.equal(overlayOf(view).label, "src/api.py");
  assert.equal(overlayOf(view).impact, undefined);

  const data = crossRepositoryImpact("w");
  await answer(impacts[0], data);
  assert.equal(overlayOf(view).impact, data);
  assert.ok(!overlayOf(view).pending && !overlayOf(view).unavailable);
  assert.match(words(view.root), /Starting from the file after the change/);
  await click(buttonNamed(view, "Change impact"));
  assert.equal(view.root.findByProps({ className: "code-map__system" }).props.hidden, true);
  await click(buttonNamed(view, "System map"));
  assert.equal(overlayOf(view).impact, data);
  assert.deepEqual([maps.length, impacts.length], [1, 1]);
  await close();
});

test("a manual inspection in a review is named as such, is not changed, and leads back to the reviewed file", async () => {
  const review = reviewed();
  const { view, maps, impacts, close } = await start(review);
  await answer(maps[0], system);
  await answer(impacts[0], crossRepositoryImpact("w"));
  const before = [...review.changed];
  await act(async () => systemMap(view).props.onInspect(placed[1]));
  assert.deepEqual(impacts[1].selection, { repository_ids: ["one", "two"], repository_id: "one", revision: REV_A, path: "src/handler.py" });
  assert.equal(overlayOf(view).impact, undefined, "the previous impact is gone while the next one is read");
  assert.equal(overlayOf(view).pending, true);
  const data = impact("w");
  await answer(impacts[1], data);
  assert.equal(overlayOf(view).impact, data);
  assert.equal(overlayOf(view).label, "src/handler.py");
  assert.equal(overlayOf(view).changed, review.changed);
  assert.deepEqual([...review.changed], before);
  assert.match(words(view.root), /Inspecting separately from the reviewed file · src\/handler\.py/);
  assert.doesNotMatch(words(view.root), /Starting from the file/);

  await click(view.root.findByProps({ "aria-label": "Back to src/api.py" }));
  assert.deepEqual(impacts[2].selection, impacts[0].selection);
  assert.match(words(view.root), /Starting from the file after the change/);
  assert.equal(maps.length, 1, "the map stays mounted");
  await close();
});

test("a scope change in a review drops the impact, keeps the diff and ignores the late answer", async () => {
  const review = reviewed();
  const { view, maps, impacts, close } = await start(review);
  await act(async () => view.root.findAllByProps({ type: "checkbox" })[0].props.onChange());
  assert.equal(impacts[0].signal.aborted, true);
  await answer(impacts[0], crossRepositoryImpact("w"));
  await answer(maps[1], { ...system, repositories: [repos[1]], files: placed.filter((file) => file.repository === "two") });
  assert.deepEqual(overlayOf(view), { changed: review.changed });
  assert.equal(impacts.length, 1);
  await close();
});

test("a normal impact reaches the map without a changed set; without an inspection there is no overlay", async () => {
  const { view, maps, impacts, close } = await start();
  await answer(maps[0], system);
  assert.equal(overlayOf(view), undefined);
  await click(buttonNamed(view, "Change impact"));
  const form = view.root.findByType("form");
  await act(async () => form.findByProps({ type: "search" }).props.onChange({ target: { value: "api" } }));
  await act(async () => form.props.onSubmit({ preventDefault() {} }));
  const data = crossRepositoryImpact("w");
  await answer(impacts[0], data);
  await click(buttonNamed(view, "System map"));
  assert.equal(overlayOf(view).impact, data);
  assert.equal(overlayOf(view).changed, undefined);
  assert.equal(overlayOf(view).label, "api");
  await close();
});

test("failed and unanalyzed inspections are unknown on the map, not empty", async () => {
  const { view, maps, impacts, close } = await start(reviewed());
  await answer(maps[0], system);
  await act(async () => impacts[0].reject(new Error("offline")));
  assert.equal(overlayOf(view).unavailable, true);
  await click(buttonNamed(view, "Change impact"));
  await click(buttonNamed(view, "Try again"));
  await answer(impacts[1], impact("w", { status: "revision_mismatch", revision: REV_B }));
  assert.equal(overlayOf(view).unavailable, true);
  assert.equal(overlayOf(view).impact, undefined);
  await close();
});

test("an impact that read another revision of any repository is not drawn on the map", async () => {
  const review = reviewed();
  const { view, maps, impacts, lists, close } = await start(review);
  await answer(maps[0], system);
  await answer(impacts[0], crossRepositoryImpact("w", { repositories: [repos[0], { ...repos[1], revision: REV_A }] }));
  assert.equal(overlayOf(view).impact, undefined);
  assert.equal(overlayOf(view).unavailable, true);
  assert.equal(overlayOf(view).changed, review.changed);
  assert.match(words(view.root), /index changed since this inspection/);
  await click(buttonNamed(view, "Reload"));
  assert.equal(lists.length, 2);
  await close();
});
