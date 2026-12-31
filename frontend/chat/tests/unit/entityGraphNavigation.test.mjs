// Run: node --import ./tests/unit/register-ts.mjs --test tests/unit/entityGraphNavigation.test.mjs
//
// Ways through the graph for a reader: following relationships and stepping back, focusing, and finding one
// relationship in a long list, with every count about what is loaded.
import assert from "node:assert/strict";
import { test } from "node:test";
import { createElement, useState } from "react";
import { graph, harness } from "./entityGraphHarness.mjs";
import { act, load, render, text } from "./renderGuardHarness.mjs";

const GRAPH = "admin/components/entityGraph";
const WINDOW = { window: { location: { origin: "https://octryx.test" } } };
const buttons = (view, label) => view.root.findAll((node) => node.type === "button" && text(node) === label);
const press = (view, label) => act(async () => buttons(view, label)[0].props.onClick());

const peers = { Queue: "Storage", Storage: "Disk", Disk: "Queue" };
const detailOf = (id) => ({ id, state: "ok", workspace_id: "ws", display_name: id, node_type: "entity", description: "", trust_level: "extracted",
  status: "extracted", truncated: false, properties: {}, source_refs: [], aliases: [], claims: [],
  relations: [{ peer_id: peers[id], peer_name: peers[id], peer_type: "entity", direction: "out", edge_type: "USES", description: "" }] });

async function detailPane(props = {}) {
  const { AdminEntityGraphDetailPanel } = load(`${GRAPH}/AdminEntityGraphDetailPanel.tsx`, {}, WINDOW);
  const calls = { focus: [], expand: [], select: null };
  function Pane() {
    const [id, select] = useState("Queue");
    calls.select = select;
    return createElement(AdminEntityGraphDetailPanel, { workspaceId: "ws", entityId: id, entityName: id, detail: detailOf(id), loading: false,
      viewEdges: [], viewIds: new Set(Object.keys(peers)), onSelect: select, onBack() {},
      onFocusNode: (node) => calls.focus.push(node), onExpand: (node) => calls.expand.push(node), ...props });
  }
  const view = await render(Pane, {});
  return { view, calls, title: () => text(view.root.findByType("h3")) };
}

test("following relationships leaves a way back, one entity at a time", async () => {
  const { view, title } = await detailPane();
  assert.equal(view.root.findAll((node) => String(node.props.className).includes("detail-previous")).length, 0);
  await press(view, "Storage");
  await press(view, "Disk");
  assert.equal(title(), "Disk");
  await press(view, "← Back to Storage");
  assert.equal(title(), "Storage");
  await press(view, "← Back to Queue");
  assert.equal(title(), "Queue");
  assert.equal(buttons(view, "← Back to Storage").length, 0);
  await act(async () => view.unmount());
});

test("an entity picked elsewhere starts afresh instead of offering a way back it never came from", async () => {
  const { view, calls, title } = await detailPane();
  await press(view, "Storage");
  await act(async () => calls.select("Disk"));
  assert.equal(title(), "Disk");
  assert.equal(view.root.findAll((node) => String(node.props.className).includes("detail-previous")).length, 0);
  await act(async () => view.unmount());
});

test("Expand adds, Focus on this narrows; the entity already in focus does not offer it again", async () => {
  const open = await detailPane();
  await press(open.view, "Expand");
  await press(open.view, "Focus on this");
  assert.deepEqual([open.calls.expand, open.calls.focus], [["Queue"], ["Queue"]]);
  await act(async () => open.view.unmount());

  const focused = await detailPane({ focusNodeId: "Queue" });
  assert.equal(buttons(focused.view, "Focus on this").length, 0);
  await act(async () => focused.view.unmount());
});

test("the Back button returns to the view before the last focus", async () => {
  const { Panel, requests } = harness();
  const view = await render(Panel, { projectId: "ws" });
  await act(async () => requests[0].resolve(graph("ws", "Start")));
  assert.equal(buttons(view, "← Back").length, 0);
  await act(async () => view.root.findByProps({ id: "focus-first" }).props.onClick());
  const focus = requests.at(-1);
  assert.match(focus.url, /focus_node_id=Start/);
  await act(async () => focus.resolve(graph("ws", "Start")));
  await press(view, "← Back");
  assert.doesNotMatch(requests.at(-1).url, /focus_node_id/);
  assert.equal(buttons(view, "← Back").length, 0);
  await act(async () => view.unmount());
});

const { EntityGraphRelationships } = load(`${GRAPH}/EntityGraphRelationships.tsx`, {}, WINDOW);
function inventoryProps(count, layer) {
  const nodes = Array.from({ length: count + 1 }, (_, index) => ({ id: `n${index}`, display_name: `Service ${index}`, node_type: "entity" }));
  const edges = nodes.slice(1).map((node, index) => ({ id: `e${index}`, source: "n0", target: node.id, edge_type: "DEPENDS_ON",
    description: `Statement ${index + 1}`, citation: `Guide ${index + 1}`, layer }));
  return { payload: { workspace_id: "ws", nodes, edges }, onSelect() {} };
}
const inventory = (count, layer) => render(EntityGraphRelationships, inventoryProps(count, layer));
const rows = (view) => view.root.findAll((node) => node.type === "tr" && node.findAll((cell) => cell.type === "td").length);
const status = (view) => text(view.root.findByProps({ className: "kg-filter__count" }));

test("a long relationship list opens in steps, filters by any word and says how much it shows", async () => {
  const view = await inventory(120);
  assert.equal(rows(view).length, 50);
  assert.equal(status(view), "Showing 50 of 120");
  await press(view, "Show more relationships");
  assert.equal(rows(view).length, 100);

  const field = () => view.root.findByProps({ type: "search" });
  await act(async () => field().props.onChange({ target: { value: "statement 117" } }));
  assert.equal(rows(view).length, 1);
  assert.match(text(rows(view)[0]), /Service 117.*depends on.*Guide 117/);
  await act(async () => field().props.onChange({ target: { value: "nothing like it" } }));
  assert.equal(status(view), "Showing 0 of 120");
  await press(view, "Clear filter");
  assert.equal(rows(view).length, 50);
  await act(async () => view.unmount());
});

test("a short list has no filter, and each cell names its column for the stacked phone view", async () => {
  const view = await inventory(2);
  assert.equal(view.root.findAllByProps({ type: "search" }).length, 0);
  assert.deepEqual(rows(view)[0].findAllByType("td").map((cell) => cell.props["data-label"]), ["Entities", "Relationship and evidence"]);
  await act(async () => view.unmount());
});

for (const [name, layer] of [["relationship", "extracted"], ["text mention", "evidence"]]) {
  test(`a ${name} filter stays visible and clearable when the view shrinks to a short list`, async () => {
    const view = await inventory(9, layer);
    await act(async () => view.root.findByProps({ type: "search" }).props.onChange({ target: { value: "nothing like it" } }));
    await act(async () => view.update(createElement(EntityGraphRelationships, inventoryProps(5, layer))));
    assert.equal(view.root.findByProps({ type: "search" }).props.value, "nothing like it");
    assert.equal(status(view), "Showing 0 of 5");
    await press(view, "Clear filter");
    assert.equal(rows(view).length, 5);
    assert.equal(view.root.findAllByProps({ type: "search" }).length, 0);
    await act(async () => view.unmount());
  });
}

test("a title filter without a match in the source map can be cleared in place", async () => {
  const { Panel, requests } = harness();
  const view = await render(Panel, { projectId: "ws", query: "term" });
  const payload = graph("ws", "term");
  Object.assign(payload.nodes[0], { layer: "evidence", node_type: "SearchTerm", matched: true });
  payload.stats.matching_sources = 3;
  await act(async () => requests[0].resolve(payload));
  await act(async () => requests[1].resolve({ workspace_id: "ws", groups: { document: 3 }, family: "document", page: 1, size: 6, total: 0, items: [] }));
  await press(view, "Clear filter");
  assert.match(requests.at(-1).url, /family=document&title=&page=1/);
  await act(async () => view.unmount());
});
