import assert from "node:assert/strict";
import { test } from "node:test";
import { createElement } from "react";
import TestRenderer from "react-test-renderer";
import { graph, harness } from "./entityGraphHarness.mjs";
const { act } = TestRenderer;

const textOf = (node) => (typeof node === "string" ? node : node.children.map(textOf).join(""));
const relation = { source: "Service", relation: "uses", target: "Library", count: 2 };
const example = { node_id: "example", from: "Service A", to: "Library B", citation: "Guide p. 4" };
const pair = (child, parent, cyclic) => ({ child, parent, count: 2, status: "suggested", ambiguous: false, cyclic });

function schema(overrides = {}) {
  return {
    workspace_id: "workspace-a", query: "", match_count: 0, source_count: 1, structured_sources: 1, node_count: 2, edge_count: 2,
    sources: [], classes: [], relations: [{ ...relation, example }], term_evidence: null, ...overrides,
  };
}

async function open(mode, answer, nodeMock = () => null) {
  const { Panel, requests } = harness();
  let view;
  act(() => { view = TestRenderer.create(createElement(Panel, { projectId: "workspace-a" }), { createNodeMock: nodeMock }); });
  await act(async () => requests[0].resolve(graph("workspace-a", "Entity A")));
  const press = (name) => act(() => view.root.findAllByType("button").find((b) => textOf(b) === name).props.onClick());
  press(mode);
  await act(async () => requests[1].resolve(answer));
  const section = () => view.root.findByProps({ "aria-label": "Workspace schema" });
  return { view, press, section, text: () => textOf(section()) };
}

test("cyclic category pairs are marked in the collapsed row, including those beyond the list", async () => {
  const { view, section, text } = await open("Taxonomy", schema({ taxonomy: {
    basis: "workspace", distinct: 30, cyclic_count: 3,
    pairs: [pair("Access", "Request", true), pair("Request", "Access", true), pair("Disk", "Hardware", false)],
  } }));
  const rows = section().findAllByType("summary").map(textOf);
  assert.deepEqual(rows.map((row) => /Cyclic/.test(row)), [true, true, false]);
  assert.match(text(), /3 category pairs form a cycle/);
  assert.match(text(), /1 of them is not listed/);
  act(() => view.unmount());
});

test("a hierarchy without cycles, or from a backend that does not report them, shows no cycle note", async () => {
  for (const extra of [{ cyclic_count: 0 }, {}]) {
    const { view, text } = await open("Taxonomy", schema({ taxonomy: {
      basis: "workspace", distinct: 1, pairs: [pair("Disk", "Hardware", undefined)], ...extra,
    } }));
    assert.doesNotMatch(text(), /cycl/i);
    act(() => view.unmount());
  }
});

test("without relation rules the relationships are stated as unchecked", async () => {
  const { view, text } = await open("Ontology", schema({ ontology: {
    relation_rules: { state: "not_configured", count: 0 }, checks: [{ ...relation, status: "unconstrained" }],
  } }));
  assert.match(text(), /No relation rules are configured/);
  assert.match(text(), /Rule status · Not checked/);
  assert.doesNotMatch(text(), /Unconstrained/);
  act(() => view.unmount());
});

test("configured rules show their count and mark a violation in the collapsed row", async () => {
  const { view, section, text } = await open("Ontology", schema({ ontology: {
    relation_rules: { state: "configured", count: 1 }, checks: [{ ...relation, status: "violation" }],
  } }));
  assert.match(text(), /Checked against 1 relation rule\./);
  assert.match(textOf(section().findByType("summary")), /Violation/);
  assert.doesNotMatch(text(), /No relation rules/);
  act(() => view.unmount());
});

test("record relationships use the rules reported with the record evidence", async () => {
  const { view, text } = await open("Ontology", schema({ relations: [], term_evidence: {
    node_count: 2, edge_count: 2, relations: [{ ...relation, example }],
    ontology: { relation_rules: { state: "not_configured", count: 0 }, checks: [{ ...relation, status: "unconstrained" }] },
  } }));
  assert.match(text(), /No relation rules are configured/);
  assert.match(text(), /Rule status · Not checked/);
  act(() => view.unmount());
});

test("the schema scrolls by keyboard and exploring a node keeps focus on its switch", async () => {
  const focused = [];
  const nodeMock = (element) => ({
    querySelector: (selector) => ({ focus: () => focused.push([element.props.className, selector]) }),
    querySelectorAll: () => [],
  });
  const { view, press, section } = await open("Ontology", schema(), nodeMock);
  const body = section().findByProps({ className: "kg-schema__body" });
  assert.equal(body.props.tabIndex, 0);
  assert.equal(body.props.role, "region");
  assert.equal(body.props["aria-label"], "Ontology");
  press("Explore source node");
  assert.deepEqual(focused, [["kg-bar__actions", '[aria-expanded="true"]']]);
  assert.equal(section().findAllByProps({ className: "kg-schema__body" }).length, 0);
  act(() => view.unmount());
});
