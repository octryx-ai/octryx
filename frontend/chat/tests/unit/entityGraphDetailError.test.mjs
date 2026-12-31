// Run: node --import ./tests/unit/register-ts.mjs --test tests/unit/entityGraphDetailError.test.mjs
//
// A failed entity lookup belongs to that entity: the next selection, a retry or closing clears it, and none of them
// reloads the graph.
import assert from "node:assert/strict";
import { test } from "node:test";
import { createElement } from "react";
import TestRenderer from "react-test-renderer";
import { graph, harness } from "./entityGraphHarness.mjs";

const { act } = TestRenderer;
const text = (node) => (typeof node === "string" ? node : node.children.map(text).join(""));

function detail(id) {
  return { state: "ok", workspace_id: "ws", id, display_name: id, node_type: "entity", relations: [], claims: [], aliases: [] };
}

async function openGraph() {
  const { Panel, requests } = harness();
  let view;
  act(() => { view = TestRenderer.create(createElement(Panel, { projectId: "ws" })); });
  const payload = graph("ws", "First");
  payload.nodes = [...payload.nodes, { ...payload.nodes[0], id: "Second", display_name: "Second" }];
  await act(async () => requests[0].resolve(payload));
  const canvas = () => view.root.find((node) => typeof node.type === "function" && node.props.onSelect && node.props.onExpand);
  const lookups = () => requests.filter((request) => request.url.includes("/graph/explorer/nodes/"));
  return {
    view, requests, canvas, lookups,
    alerts: () => view.root.findAll((node) => node.props.role === "alert"),
    select: (id) => act(async () => canvas().props.onSelect(id)),
    fail: () => act(async () => lookups().at(-1).reject(new Error("Lookup failed"))),
    succeed: (id) => act(async () => lookups().at(-1).resolve(detail(id))),
  };
}

test("a later successful selection clears the failed lookup", async () => {
  const page = await openGraph();
  await page.select("First");
  await page.fail();
  assert.match(text(page.alerts()[0]), /Lookup failed/);
  await page.select("Second");
  await page.succeed("Second");
  assert.equal(page.canvas().props.detail.display_name, "Second");
  assert.equal(page.alerts().length, 0);
  act(() => page.view.unmount());
});

test("closing after a failed lookup clears it", async () => {
  const page = await openGraph();
  await page.select("First");
  await page.fail();
  assert.equal(page.alerts().length, 1);
  await act(async () => page.canvas().props.onClose());
  assert.equal(page.alerts().length, 0);
  act(() => page.view.unmount());
});

test("retrying the lookup keeps the selection and the expanded entities", async () => {
  const page = await openGraph();
  await act(async () => page.canvas().props.onExpand("First"));
  await act(async () => page.requests.at(-1).resolve({ ...graph("ws", "Added"), mode: "expand", additive: true, expand_node_id: "First",
    edges: [{ id: "e1", source: "First", target: "Added", edge_type: "OWNS", description: "" }] }));
  const shown = () => page.canvas().props.nodes.map((node) => node.id).sort().join();
  assert.equal(shown(), "Added,First,Second");

  await page.select("First");
  await page.fail();
  const before = page.requests.length;
  const retry = page.alerts()[0].findByType("button");
  assert.equal(text(retry), "Retry details");
  let focused = false;
  const panel = { querySelector: () => ({ focus: () => { focused = true; } }) };
  await act(async () => retry.props.onClick({ currentTarget: { closest: () => panel } }));
  assert.equal(focused, true);
  assert.equal(page.requests.length, before + 1, "only the lookup is asked again");
  assert.match(page.requests.at(-1).url, /\/nodes\/First$/);
  await page.succeed("First");
  assert.equal(page.alerts().length, 0);
  assert.equal(page.canvas().props.selectedId, "First");
  assert.equal(shown(), "Added,First,Second");
  act(() => page.view.unmount());
});

test("a graph that fails to load still offers Retry graph", async () => {
  const { Panel, requests } = harness();
  let view;
  act(() => { view = TestRenderer.create(createElement(Panel, { projectId: "ws" })); });
  await act(async () => requests[0].reject(new Error("Graph failed")));
  const alert = view.root.find((node) => node.props.role === "alert");
  assert.match(text(alert), /Graph failed/);
  assert.equal(text(alert.findByType("button")), "Retry graph");
  act(() => view.unmount());
});
