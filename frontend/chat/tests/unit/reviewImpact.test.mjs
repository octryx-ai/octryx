import assert from "node:assert/strict";
import { test } from "node:test";
import { indexedSide, reviewStart } from "../../src/chat/coding/changes/reviewImpactModel.ts";

const origin = { repositoryId: "source", base: "a".repeat(40), head: "b".repeat(40) };
const file = { old_path: "old.ts", new_path: "new.ts", withheld: null };
const graph = { id: origin.repositoryId, run_id: "index", revision_kind: "commit", revision: origin.head };

test("a rename follows the file path at the indexed commit, including the pre-change view", () => {
  const start = reviewStart(file, origin);
  assert.equal(indexedSide(start, [graph]).path, file.new_path);
  assert.deepEqual(indexedSide(start, [{ ...graph, revision: origin.base }]),
    { repositoryId: graph.id, revision: origin.base, path: file.old_path, side: "before" });
});

test("a review never borrows evidence from an unrelated repository, revision or index run", () => {
  const start = reviewStart(file, origin);
  for (const patch of [{ id: "other" }, { revision: "other" }, { revision_kind: "index_run" }, { run_id: null }]) {
    assert.equal(indexedSide(start, [{ ...graph, ...patch }]), null);
  }
});

test("withheld files are excluded and added or deleted paths require the correct side", () => {
  assert.equal(reviewStart({ ...file, withheld: "restricted" }, origin), null);
  assert.equal(indexedSide(reviewStart({ ...file, new_path: null }, origin), [graph]), null);
  assert.equal(indexedSide(reviewStart({ ...file, old_path: null }, origin), [{ ...graph, revision: origin.base }]), null);
  assert.equal(reviewStart(file, { ...origin, base: null, head: null }), null);
});
