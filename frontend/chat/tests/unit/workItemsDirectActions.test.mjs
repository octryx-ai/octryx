// Run: node --import ./tests/unit/register-ts.mjs --test tests/unit/workItemsDirectActions.test.mjs
//
// Active filters are visible and removable, an item opens at its source from the list, and an empty list offers
// only what the person may do.
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { test } from "node:test";
import { createElement } from "react";
import { SRC, act, button, byTestId, item, plain, render, text, workModules } from "./workLocaleSupport.mjs";

const noop = () => {};
const OPTIONS = { sourceStatuses: ["In Progress"], assignees: ["acc-alex"], sourceTypes: ["jira"], sourceProjects: ["BRD"],
  workStates: ["blocked"], syncStates: ["unchanged"], labels: ["web"], fixVersions: [], sprints: [] };

function filterBar(modules, filters, options) {
  const { WorkFiltersBar } = modules.load("chat/work/WorkFilters.tsx");
  const changes = [];
  const view = render(createElement(WorkFiltersBar, { filters, setFilters: (next) => changes.push(plain(next)), options: OPTIONS,
    projects: [], assigneeLabels: { "acc-alex": "Jane Doe" }, workflows: [] }), options);
  return { view, changes };
}

test("each active filter is a chip that removes only itself; reset clears all and focuses the search", () => {
  const modules = workModules();
  const { EMPTY_WORK_FILTERS } = modules.load("chat/work/workUtils.ts");
  const active = { ...EMPTY_WORK_FILTERS, search: "login", sourceStatuses: ["In Progress"], assignees: ["acc-alex"], workState: "blocked" };
  const focused = [];
  const { view, changes } = filterBar(modules, active, {
    createNodeMock: (element) => ({ focus: () => focused.push(element.props.type) }),
  });
  const chips = () => byTestId(view.root, "work-filter-chip");
  assert.deepEqual(chips().map(text), ["Source status: In Progress", "Assignee: Jane Doe", "Work state: Blocked"]);
  assert.equal(chips()[1].props["aria-label"], "Remove filter Assignee: Jane Doe");
  act(() => chips()[1].props.onClick());
  assert.deepEqual(changes.at(-1), plain({ ...active, assignees: [] }));
  act(() => byTestId(view.root, "work-filter-reset")[0].props.onClick());
  assert.deepEqual(changes.at(-1), plain(EMPTY_WORK_FILTERS));
  assert.deepEqual(focused, ["search", "search"]);
  modules.speak("de");
  assert.deepEqual(chips().map(text), ["Quellstatus: In Progress", "Zugewiesen an: Jane Doe", "Arbeitsstatus: Blockiert"]);
  assert.equal(text(byTestId(view.root, "work-filter-reset")[0]), "Filter zurücksetzen");
  act(() => view.unmount());
});

test("without an active filter there is nothing to reset; a search alone can be reset", () => {
  const modules = workModules();
  const { EMPTY_WORK_FILTERS } = modules.load("chat/work/workUtils.ts");
  const none = filterBar(modules, EMPTY_WORK_FILTERS);
  assert.equal(byTestId(none.view.root, "work-filter-chips").length, 0);
  const search = filterBar(modules, { ...EMPTY_WORK_FILTERS, search: "login" });
  assert.equal(byTestId(search.view.root, "work-filter-chip").length, 0);
  assert.equal(byTestId(search.view.root, "work-filter-reset").length, 1);
  act(() => { none.view.unmount(); search.view.unmount(); });
});

test("Escape closes an open filter list and returns the focus to its button", () => {
  const listeners = {};
  const document = { addEventListener: (name, listener) => { listeners[name] = listener; }, removeEventListener: noop };
  const modules = workModules({ document });
  const { EMPTY_WORK_FILTERS } = modules.load("chat/work/workUtils.ts");
  const focused = [];
  const { view } = filterBar(modules, EMPTY_WORK_FILTERS, {
    createNodeMock: (element) => ({ focus: () => focused.push(element.props.className), contains: () => true }),
  });
  const trigger = () => view.root.findAll((node) => node.type === "button" && node.props.className === "work-filter-multi__trigger")[0];
  act(() => trigger().props.onClick());
  assert.equal(trigger().props["aria-expanded"], true);
  act(() => listeners.keydown({ key: "Escape" }));
  assert.equal(trigger().props["aria-expanded"], false);
  assert.deepEqual(focused, ["work-filter-multi__trigger"]);
  act(() => view.unmount());
});

test("card and row link to the item's source without opening the item; an unsafe address gives no link", () => {
  const { load } = workModules();
  const { WorkBoard, WorkTable } = load("chat/work/WorkAreaViews.tsx");
  const items = [item({ source_url: "https://jira.example.com/browse/BRD-1" }),
    item({ id: "wi-2", source_key: "BRD-2", source_url: "javascript:alert(1)" })];
  for (const View of [WorkBoard, WorkTable]) {
    const opened = [];
    const view = render(createElement(View, { items, hasIntakes: true, onOpenItem: (entry) => opened.push(entry.id) }));
    const links = byTestId(view.root, "work-source-link");
    assert.deepEqual(links.map((link) => link.props.href), ["https://jira.example.com/browse/BRD-1"]);
    assert.equal(links[0].props["aria-label"], "Open BRD-1 in Jira");
    assert.equal(links[0].props.rel, "noopener noreferrer");
    let stopped = 0;
    act(() => links[0].props.onClick({ stopPropagation: () => { stopped += 1; } }));
    assert.equal(stopped, 1);
    assert.deepEqual(opened, []);
    act(() => view.unmount());
  }
});

test("a filtered list offers the reset; a reader is never offered a manager's page", () => {
  const { load } = workModules();
  const { WorkBoard } = load("chat/work/WorkAreaViews.tsx");
  const { WorkAccessContext } = load("chat/work/workAccess.ts");
  const labelsFor = (canManage, gap) => {
    const actions = [];
    const board = createElement(WorkBoard, { items: [], hasIntakes: false, gap, onOpenItem: noop, onEmptyAction: (action) => actions.push(action) });
    const view = render(createElement(WorkAccessContext.Provider, { value: canManage }, board));
    const labels = view.root.findAll((node) => node.type === "button").map(text);
    if (gap === "filtered") {
      act(() => button(view.root, "Reset filters").props.onClick());
      assert.deepEqual(actions, ["resetFilters"]);
    }
    act(() => view.unmount());
    return labels;
  };
  assert.deepEqual(labelsFor(true, "filtered"), ["Reset filters", "Open Intake"]);
  assert.deepEqual(labelsFor(false, "filtered"), ["Reset filters"]);
  assert.deepEqual(labelsFor(true, "empty"), ["Open Intake", "Open connectors"]);
  assert.deepEqual(labelsFor(false, "empty"), []);
});

test("phone: the board stacks, controls are touch-sized, and no detail column narrows the list", () => {
  const css = (file) => fs.readFileSync(path.join(SRC, file), "utf8");
  const phone = css("styles/chat/phase20-work.css").split("@media (max-width: 760px)").slice(1).join("");
  assert.match(phone, /\.work-board \{ display: flex; flex-direction: column;/);
  assert.match(phone, /\.work-source-link \{ width: var\(--ds-control-touch\); height: var\(--ds-control-touch\); \}/);
  for (const file of ["work-area-main.css", "work-area-narrow.css"]) assert.doesNotMatch(css(`styles/chat/${file}`), /has-detail/);
});
