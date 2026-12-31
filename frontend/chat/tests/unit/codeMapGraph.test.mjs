import assert from "node:assert/strict";
import { test } from "node:test";

import { additionalLinks, buildImpactGraph, orderForGraph, PAGE_SIZE } from "../../src/chat/coding/map/codeMapLayout.ts";
import { buildImpactMap } from "../../src/chat/coding/map/codeMapModel.ts";
import { chain, crossRepositoryImpact, node } from "./codeMapSupport.mjs";

test("the selected branch crosses repositories without promoting candidate links to verified ones", () => {
  const map = orderForGraph(buildImpactMap(crossRepositoryImpact("workspace")));
  const graph = buildImpactGraph(map, map.paths.page);
  const selected = graph.edges.filter((edge) => edge.onChain);
  assert.deepEqual(selected.map(({ from, to, level }) => [from, to, level]),
    [["api", "client", "partial"], ["client", "page", "unknown"]]);
  assert.deepEqual(graph.edges.filter((edge) => !edge.onChain).map((edge) => edge.to), ["handler"]);
  assert.equal(new Set(graph.nodes.map((item) => item.compactTop)).size, 4);
});

test("every sibling is reachable through paging and only its recorded edges are drawn", () => {
  const root = node("start", "one");
  const children = Array.from({ length: 2 * PAGE_SIZE + 1 }, (_, i) => node("item" + i, "one"));
  const paths = children.map((item) => chain(item, [root.id, item.id], ["calls"], ["EXTRACTED"], "static"));
  const map = orderForGraph(buildImpactMap({ nodes: [root, ...children], seed_ids: [root.id], paths }));
  const shown = [];
  let current = children[0].id;
  while (current) {
    assert.ok(!shown.includes(current));
    const graph = buildImpactGraph(map, map.paths[current]);
    const column = graph.columns[1];
    assert.equal(graph.edges.length, column.shown.length);
    assert.ok(graph.edges.every((edge) => edge.from === root.id && column.shown.includes(edge.to)));
    assert.equal(graph.edges.find((edge) => edge.onChain).to, current);
    shown.push(...column.shown);
    current = column.next;
  }
  assert.deepEqual(shown, children.map((child) => child.id));
});

test("alternate paths, parallel relations and links between siblings remain discoverable", () => {
  const map = buildImpactMap(crossRepositoryImpact("workspace"));
  const link = (id, source, target) => ({ id, source_node_id: source, target_node_id: target });
  const { links, counts } = additionalLinks(map, [
    link("edge-client", "client", "api"), link("alternate", "page", "handler"),
    link("sibling", "client", "handler"), link("parallel", "client", "api"),
  ]);
  assert.deepEqual(links.map((edge) => edge.id), ["alternate", "sibling", "parallel"]);
  assert.equal(counts.get("handler"), 2);
  assert.equal(counts.get("client"), 2);
});
