// Run: node --import ./tests/unit/register-ts.mjs --test tests/unit/workItemsComplete.test.mjs
//
// The whole Work item list (`loadWorkItems(null, …)`): past 1000 items, a few pages at a time, and never short without
// saying so.
import assert from "node:assert/strict";
import { test } from "node:test";

import { loadWorkItems } from "../../src/chat/work/workApi.ts";
import { WORK_ITEM_PAGES_AT_ONCE } from "../../src/chat/work/workItemsPaging.ts";

const rows = (count) => Array.from({ length: count }, (_, index) => ({ id: `wi-${index}`, title: `Item ${index}` }));
const ids = (items) => items.map((item) => item.id);
const tick = () => new Promise((resolve) => setImmediate(resolve));

// `before(call, list)` runs ahead of each answer and may change the list or throw.
function serve(list, { before = () => {}, total = true, cap = Infinity } = {}) {
  const seen = { offsets: [], scopes: new Set(), open: 0, most: 0 };
  globalThis.fetch = async (url) => {
    const params = new URL(String(url), "http://x").searchParams;
    const offset = Number(params.get("offset"));
    seen.offsets.push(offset);
    seen.scopes.add(params.get("project_id"));
    const call = seen.offsets.length;
    seen.open += 1;
    seen.most = Math.max(seen.most, seen.open);
    await tick();
    seen.open -= 1;
    if (before(call, list) === "fail") {
      return { ok: false, status: 503, statusText: "Unavailable", json: async () => ({ detail: "down" }) };
    }
    const items = list.slice(offset, offset + Math.min(cap, Number(params.get("limit"))));
    const next = offset + items.length < list.length ? offset + items.length : null;
    const body = { items, offset, next_offset: next, ...(total ? { total: list.length } : {}) };
    return { ok: true, status: 200, statusText: "", json: async () => body };
  };
  return seen;
}

test("every item past 1000 is loaded in order, at most four pages at a time", async () => {
  const list = rows(2350);
  const seen = serve(list);
  assert.deepEqual(ids(await loadWorkItems(null, "ws-1")), ids(list));
  assert.equal(seen.offsets.length, 12);
  assert.equal(seen.most, WORK_ITEM_PAGES_AT_ONCE);
  assert.deepEqual([...seen.scopes], ["ws-1"], "every page stays in the Workspace");
});

test("page boundaries, an empty list and a server that caps the page size are complete", async () => {
  for (const [count, calls] of [[0, 1], [200, 1], [1000, 5], [1001, 6]]) {
    const seen = serve(rows(count));
    assert.equal((await loadWorkItems(null)).length, count);
    assert.equal(seen.offsets.length, calls, `${count} items`);
  }
  const list = rows(1050);
  serve(list, { cap: 100 });
  assert.deepEqual(ids(await loadWorkItems(null)), ids(list));
});

test("a server without a total is followed to its last page", async () => {
  const list = rows(1250);
  const seen = serve(list, { total: false });
  assert.deepEqual(ids(await loadWorkItems(null)), ids(list));
  assert.equal(seen.most, 1);
});

test("an explicit limit and the default still stop there", async () => {
  serve(rows(1300));
  assert.equal((await loadWorkItems(1000)).length, 1000);
  assert.equal((await loadWorkItems()).length, 1000);
  assert.equal((await loadWorkItems(250)).length, 250);
});

test("an item that moves to the front or is deleted while the list loads hides no other item", async () => {
  const changes = {
    moved: (call, list) => { if (call === 2) list.unshift(list.pop()); },
    deleted: (call, list) => { if (call === 2) list.shift(); },
  };
  for (const [name, before] of Object.entries(changes)) {
    const list = rows(1200);
    serve(list, { before });
    const loaded = ids(await loadWorkItems(null));
    assert.equal(new Set(loaded).size, loaded.length, `${name}: no item twice`);
    assert.deepEqual(loaded, ids(list), name);
  }
});

test("a list that stays short is reported, and rejects when nobody listens", async () => {
  // The total counts more items than the pages hold.
  const short = () => {
    globalThis.fetch = async (url) => {
      const offset = Number(new URL(String(url), "http://x").searchParams.get("offset"));
      const items = rows(300).slice(offset, offset + 200);
      const body = { items, total: 310, next_offset: offset ? null : 200 };
      return { ok: true, status: 200, statusText: "", json: async () => body };
    };
  };
  short();
  const reported = [];
  const items = await loadWorkItems(null, "", { onIncomplete: (...counts) => reported.push(counts) });
  assert.equal(items.length, 300);
  assert.deepEqual(reported, [[300, 310]]);
  await assert.rejects(loadWorkItems(null), /Only 300 of 310/);
});

test("a failed page rejects the load and stops the remaining pages", async () => {
  const seen = serve(rows(4000), { before: (call) => (call === 3 ? "fail" : undefined) });
  await assert.rejects(loadWorkItems(null));
  for (let i = 0; i < 5; i += 1) await tick();
  assert.ok(seen.offsets.length < 10, `asked for ${seen.offsets.length} of 20 pages`);
});

test("a load nobody waits for asks for no further page", async () => {
  let current = true;
  const seen = serve(rows(4000), { before: (call) => { if (call === 2) current = false; } });
  await assert.rejects(loadWorkItems(null, "ws-1", { isCurrent: () => current }));
  for (let i = 0; i < 5; i += 1) await tick();
  assert.ok(seen.offsets.length <= 1 + WORK_ITEM_PAGES_AT_ONCE);
});
