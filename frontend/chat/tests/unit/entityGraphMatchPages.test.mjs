import assert from "node:assert/strict";
import { test } from "node:test";
import { createElement } from "react";
import TestRenderer from "react-test-renderer";
import { graph, harness } from "./entityGraphHarness.mjs";
const { act } = TestRenderer;

const textOf = (node) => (typeof node === "string" ? node : node.children.map(textOf).join(""));
const nav = (view) => view.root.findAll((node) => node.type === "nav" && node.props["aria-label"] === "Matching entity pages")[0];
const button = (view, label) => nav(view).findAllByType("button").find((item) => textOf(item) === label);
const param = (request, name) => new URL(request.url, "https://local.test").searchParams.get(name);

function answer(count, matches) {
  const base = graph("workspace-a", "");
  const nodes = Array.from({ length: count }, (_, index) => ({ id: `n${matches.page}-${index}`, display_name: `Order ${matches.page}-${index}`,
    node_type: "Service", description: "", degree: 0, trust_level: "deterministic", matched: true, layer: "operations" }));
  return { ...base, store: "workspace_graph", nodes, match_ids: nodes.map((node) => node.id), truncated: true,
    stats: { ...base.stats, shown_nodes: count, node_types: { Service: count }, structured_matches: matches } };
}

async function open(matches, count) {
  const { Panel, requests } = harness(); let view;
  act(() => { view = TestRenderer.create(createElement(Panel, { projectId: "workspace-a", query: "order" })); });
  await act(async () => requests.at(-1).resolve(answer(count, matches)));
  return { view, requests };
}

test("a cut search states the total and every matching entity can be browsed", async () => {
  const { view, requests } = await open({ total: 80, page: 0, page_size: 50, has_next: true }, 50);
  assert.equal(textOf(nav(view)), "50 matches loaded Browse all 80 matching entities", "the total is stated once");
  assert.equal(param(requests.at(-1), "match_page"), null);

  act(() => button(view, "Browse all 80 matching entities").props.onClick());
  assert.equal(param(requests.at(-1), "match_page"), "1");
  assert.equal(param(requests.at(-1), "query"), "order");
  await act(async () => requests.at(-1).resolve(answer(50, { total: 80, page: 1, page_size: 50, has_next: true })));
  assert.equal(button(view, "Previous entities").props.disabled, true);

  act(() => button(view, "Next entities").props.onClick());
  assert.equal(param(requests.at(-1), "match_page"), "2");
  assert.equal(button(view, "Next entities").props.disabled, true);
  await act(async () => requests.at(-1).resolve(answer(30, { total: 80, page: 2, page_size: 50, has_next: false })));
  assert.match(textOf(nav(view)), /Page 2 of 2 · 80 matching entities/);
  assert.equal(button(view, "Next entities").props.disabled, true);
  assert.match(textOf(view.root.findByProps({ id: "canvas" })), /Order 2-29/);

  act(() => button(view, "Back to search results").props.onClick());
  assert.equal(param(requests.at(-1), "match_page"), null);
  act(() => view.unmount());
});

test("a page that no longer exists follows the page the server answered with", async () => {
  const { view, requests } = await open({ total: 160, page: 0, page_size: 50, has_next: true }, 50);
  act(() => button(view, "Browse all 160 matching entities").props.onClick());
  await act(async () => requests.at(-1).resolve(answer(50, { total: 160, page: 1, page_size: 50, has_next: true })));
  act(() => button(view, "Next entities").props.onClick());
  await act(async () => requests.at(-1).resolve(answer(10, { total: 10, page: 1, page_size: 50, has_next: false })));
  assert.match(textOf(nav(view)), /Page 1 of 1 · 10 matching entities/);
  assert.equal(button(view, "Previous entities").props.disabled, true);
  act(() => view.unmount());
});

test("a new search leaves the entity pages, and a complete result offers none", async () => {
  const { Panel, requests } = harness(); let view;
  act(() => { view = TestRenderer.create(createElement(Panel, { projectId: "workspace-a", query: "order" })); });
  await act(async () => requests.at(-1).resolve(answer(50, { total: 80, page: 0, page_size: 50, has_next: true })));
  act(() => button(view, "Browse all 80 matching entities").props.onClick());
  act(() => view.update(createElement(Panel, { projectId: "workspace-a", query: "invoice" })));
  assert.equal(param(requests.at(-1), "query"), "invoice");
  assert.equal(param(requests.at(-1), "match_page"), null);
  await act(async () => requests.at(-1).resolve(answer(3, { total: 3, page: 0, page_size: 50, has_next: false })));
  assert.equal(nav(view), undefined);
  act(() => view.unmount());
});
