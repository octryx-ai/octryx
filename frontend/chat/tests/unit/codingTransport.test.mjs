import assert from "node:assert/strict";
import { test } from "node:test";
import { getRunChanges } from "../../src/chat/coding/changes/transport.ts";
import { inspectImpact, listGraph } from "../../src/chat/coding/map/transport.ts";

function requests(t, replies) {
  const calls = [];
  t.mock.method(globalThis, "fetch", async (url, init) => {
    calls.push({url: new URL(url, "https://example.test"), init});
    return Response.json(replies.shift() ?? {});
  });
  return calls;
}

test("the first change read does not ask for an empty revision, later reads pin the captured version", async t => {
  const calls = requests(t, []);
  const signal = new AbortController().signal;
  for (const revision of ["", "rev1"]) await getRunChanges("run a", ["one", "two"], revision, signal);
  for (const { url, init } of calls) {
    assert.equal(url.pathname, "/api/v1/workflow-runs/run%20a/change");
    assert.deepEqual(url.searchParams.getAll("repository_ids"), ["one", "two"]);
    assert.equal(init.signal, signal);
    assert.equal(init.cache, "no-store");
  }
  assert.equal(calls[0].url.searchParams.has("expected_revision"), false);
  assert.equal(calls[1].url.searchParams.get("expected_revision"), "rev1");
});

test("the code map reads its catalog before requesting impact with an explicit scope and origin", async t => {
  const items = [{id:"client"}, {id:"service"}];
  const calls = requests(t, [
    {workspace_id:"w", items, max_selection: 25},
    {workspace_id:"w", repositories:items},
  ]);
  const signal = new AbortController().signal;
  const summary = await listGraph("w", signal);
  const ids = summary.repositories.map(repo => repo.id);
  await inspectImpact("w", {repository_ids:ids, repository_id:"service", revision:"v3", path:"src/api.ts"}, signal);
  assert.deepEqual(calls.map(call => call.url.pathname.split("/").pop()), ["repositories","summary","impact"]);
  for (const {url, init} of calls.slice(1)) {
    assert.deepEqual(url.searchParams.getAll("repository_ids"), ["client","service"]);
    assert.equal(init.signal, signal);
  }
  const params = calls[2].url.searchParams;
  assert.equal(params.get("repository_id"), "service");
  assert.equal(params.get("expected_revision"), "v3");
  assert.equal(params.get("path"), "src/api.ts");
});

test("a response from another workspace cannot populate the map", async t => {
  const calls = requests(t, [{workspace_id:"other",items:[{id:"foreign"}],max_selection:25}]);
  await assert.rejects(listGraph("w", new AbortController().signal), /Invalid workspace/);
  assert.equal(calls.length, 1);
});
