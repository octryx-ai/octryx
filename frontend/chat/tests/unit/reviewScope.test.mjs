import assert from "node:assert/strict";
import { test } from "node:test";
import { incompleteChanges, reviewDependencies, visibleChanges } from "../../src/chat/coding/changes/reviewScope.ts";
import { REV_A, REV_B, crossRepositoryImpact } from "./codeMapSupport.mjs";

test("the visible diff matches a rename on either side and never another repository, commit or withheld file", () => {
  const impact = crossRepositoryImpact("w");
  const [client, handler, page] = impact.paths;
  const compare = (patch, file = { old_path: "before", new_path: client.path }) => {
    const checkout = { repository_id: "two", base: REV_A, head: REV_B, state: "available", files: [file], ...patch };
    const keys = visibleChanges({ checkouts: [checkout] });
    return reviewDependencies(impact, keys).map((row) => row.id);
  };
  assert.deepEqual(compare({}), [page.node_id, handler.node_id]);
  assert.deepEqual(compare({ base: REV_B, head: REV_A }, { old_path: client.path, new_path: "after" }), [page.node_id, handler.node_id]);
  for (const patch of [{ repository_id: "one" }, { head: REV_A }, { state: "unavailable" },
    { files: [{ new_path: client.path, withheld: "restricted" }] }]) {
    assert.deepEqual(compare(patch), ["client", "page", "handler"]);
  }
});

test("one trace per affected file, nearest first, preferring other repositories", () => {
  const impact = crossRepositoryImpact("w");
  impact.paths.unshift({ ...impact.paths[0], node_id: "indirect", distance: 3 });
  assert.deepEqual(reviewDependencies(impact, visibleChanges(null)).map((row) => row.id), ["client", "page", "handler"]);
});

test("unknown and omitted changes cannot be counted as an empty diff", () => {
  const check = (patch) => incompleteChanges({ complete: true, checkouts: [
    { state: "available", head: REV_B, base: REV_A, files: [{ new_path: "added.ts" }], ...patch },
  ] });
  assert.equal(check({}), false);
  for (const patch of [{ state: "unavailable" }, { files_truncated: true }, { total_files: 2 },
    { files: [{ new_path: "file", withheld: "view_limit" }] }, { head: null }]) assert.equal(check(patch), true);
  assert.equal(incompleteChanges(null), true);
  assert.equal(incompleteChanges({ complete: false, checkouts: [] }), true);
});
