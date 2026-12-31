// Run: node --import ./tests/unit/register-ts.mjs --test tests/unit/foundryList.test.mjs
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { createElement } from "react";
import TestRenderer from "react-test-renderer";

import { StandardList } from "../../src/foundry/StandardList";

const { act } = TestRenderer;
globalThis.IS_REACT_ACT_ENVIRONMENT = true;

const ROWS = [
  { id: "a", name: "Alpha", count: 1 },
  { id: "b", name: "Beta", count: 2 },
];
const SPEC = {
  title: "Items",
  empty: "No items yet.",
  keyOf: (row) => row.id,
  columns: [
    { id: "name", label: "Name", cell: (row) => createElement("strong", null, row.name) },
    { id: "count", label: "Count", align: "right", cell: (row) => row.count },
  ],
};
const SEARCH_SPEC = { ...SPEC, searchText: (row) => row.name };

const element = (props) => createElement(StandardList, { spec: SPEC, rows: ROWS, ...props });

function mount(props = {}, options) {
  let view;
  act(() => { view = TestRenderer.create(element(props), options); });
  return view;
}

const text = (node) => (typeof node === "string" ? node : node.children.map(text).join(""));
const tags = (view, type) => view.root.findAll((node) => node.type === type);
const byRole = (view, role) =>
  view.root.findAll((node) => typeof node.type === "string" && node.props.role === role);
const bodyRows = (view) => tags(view, "tbody").flatMap((body) => body.findAll((node) => node.type === "tr"));
const status = (view) => text(byRole(view, "status")[0]);
const type = (view, value) =>
  act(() => tags(view, "input")[0].props.onChange({ target: { value }, currentTarget: { value } }));

test("renders a captioned table with column headers and trusted cells", () => {
  const view = mount();
  assert.equal(text(tags(view, "caption")[0]), "Items");
  assert.deepEqual(tags(view, "th").map((node) => [text(node), node.props.scope]), [["Name", "col"], ["Count", "col"]]);
  assert.equal(bodyRows(view).length, 2);
  assert.deepEqual(tags(view, "strong").map(text), ["Alpha", "Beta"]);
  assert.equal(tags(view, "input").length, 0);
  assert.equal(status(view), "");
});

test("keeps table semantics when stacked and hides the visual labels from assistive technology", () => {
  const view = mount();
  assert.equal(byRole(view, "table").length, 1);
  assert.equal(byRole(view, "row").length, 3);
  assert.equal(byRole(view, "cell").length, 4);
  const labels = view.root.findAll((node) => node.props.className === "fdy-list__label");
  assert.deepEqual(labels.map(text), ["Name", "Count", "Name", "Count"]);
  assert.ok(labels.every((node) => node.props["aria-hidden"] === true));
});

test("the overflow region is named and reachable by keyboard", () => {
  const region = byRole(mount(), "region")[0];
  assert.equal(region.props.tabIndex, 0);
  assert.ok(region.props["aria-labelledby"]);
});

test("initial loading is announced without claiming the list is empty", () => {
  const view = mount({ rows: [], loading: true });
  assert.equal(status(view), "Loading…");
  assert.equal(tags(view, "table").length, 0);
  assert.equal(byRole(view, "group")[0].props["aria-busy"], true);
});

test("refreshing keeps the current rows", () => {
  const view = mount({ loading: true });
  assert.equal(status(view), "Refreshing…");
  assert.equal(bodyRows(view).length, 2);
});

test("an empty list shows its own message", () => {
  const view = mount({ rows: [] });
  assert.equal(status(view), "No items yet.");
  assert.equal(tags(view, "table").length, 0);
});

test("an error is an alert with retry and is not reported as empty", () => {
  let retries = 0;
  const view = mount({ rows: [], error: "Could not load items.", onRetry: () => { retries += 1; } });
  assert.match(text(byRole(view, "alert")[0]), /Could not load items\./);
  assert.equal(status(view), "");
  const button = tags(view, "button")[0];
  assert.equal(button.props.type, "button");
  act(() => button.props.onClick());
  assert.equal(retries, 1);
});

test("an error keeps earlier rows, and retry appears only when supported", () => {
  const view = mount({ error: "Refresh failed." });
  assert.equal(bodyRows(view).length, 2);
  assert.equal(tags(view, "button").length, 0);
});

test("retry stays focusable but inert while loading", () => {
  let retries = 0;
  const view = mount({ rows: [], error: "Failed.", loading: true, onRetry: () => { retries += 1; } });
  const button = tags(view, "button")[0];
  assert.equal(button.props["aria-disabled"], true);
  assert.equal(button.props.disabled, undefined);
  act(() => button.props.onClick());
  assert.equal(retries, 0);
});

test("filters locally, ignoring case and surrounding spaces", () => {
  const view = mount({ spec: { ...SEARCH_SPEC, searchLabel: "Find items" } });
  assert.equal(text(tags(view, "label")[0]), "Find items");
  assert.equal(tags(view, "label")[0].props.htmlFor, tags(view, "input")[0].props.id);
  type(view, "  bET ");
  assert.deepEqual(tags(view, "strong").map(text), ["Beta"]);
  assert.equal(status(view), "1 of 2 shown");
});

test("no matches can be cleared, returning focus to the search field", () => {
  let focused = 0;
  const view = mount(
    { spec: SEARCH_SPEC },
    { createNodeMock: (node) => (node.type === "input" ? { focus: () => { focused += 1; } } : null) },
  );
  type(view, "missing");
  assert.equal(status(view), "No matches.");
  assert.equal(tags(view, "table").length, 0);
  act(() => tags(view, "button")[0].props.onClick());
  assert.equal(bodyRows(view).length, 2);
  assert.equal(focused, 1);
});

test("Escape clears a filter before reaching the host, then passes through", () => {
  const view = mount({ spec: SEARCH_SPEC });
  type(view, "beta");
  let handled = 0;
  const event = { key: "Escape", preventDefault: () => {}, stopPropagation: () => { handled += 1; } };
  act(() => tags(view, "input")[0].props.onKeyDown(event));
  assert.equal(tags(view, "input")[0].props.value, "");
  assert.equal(bodyRows(view).length, 2);
  act(() => tags(view, "input")[0].props.onKeyDown(event));
  assert.equal(handled, 1);
});

test("missing or duplicate row keys and column ids are explicit errors", () => {
  const cases = [
    [{ rows: [ROWS[0], ROWS[0]] }, /row keys/],
    [{ rows: [{ ...ROWS[0], id: "" }] }, /row keys/],
    [{ spec: { ...SPEC, columns: [SPEC.columns[0], SPEC.columns[0]] } }, /column ids/],
  ];
  for (const [props, message] of cases) {
    const view = mount(props);
    assert.match(text(byRole(view, "alert")[0]), message);
    assert.equal(tags(view, "table").length, 0);
    act(() => view.unmount());
  }
});

test("a duplicate key hidden by the filter is still reported", () => {
  const view = mount({ spec: SEARCH_SPEC });
  type(view, "beta");
  act(() => view.update(element({ spec: SEARCH_SPEC, rows: [...ROWS, ROWS[0]] })));
  assert.equal(byRole(view, "alert").length, 1);
});

test("styles use only fdy- classes, known theme tokens and a container query", () => {
  const read = (path) => readFileSync(new URL(path, import.meta.url), "utf8");
  const css = read("../../src/foundry/standard-list.css").replace(/\/\*[\s\S]*?\*\//g, "");
  const theme = read("../../src/styles/chat/theme-tokens.css");
  const tokens = [...css.matchAll(/var\((--[\w-]+)/g)].map((match) => match[1]);
  assert.ok(tokens.length > 0);
  for (const token of tokens) {
    assert.ok(token.startsWith("--cs-") && theme.includes(`${token}:`), `unknown token ${token}`);
  }
  for (const [, selectors] of css.matchAll(/([^{}]+)\{/g)) {
    if (selectors.trim().startsWith("@")) continue;
    for (const selector of selectors.split(",")) assert.match(selector.trim(), /^\.fdy-/);
  }
  assert.match(css, /@container fdy-list/);
});
