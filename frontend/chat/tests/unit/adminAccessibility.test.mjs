import assert from "node:assert/strict";
import { test } from "node:test";
import { createElement } from "react";
import TestRenderer from "react-test-renderer";

import { NO_FILTERS } from "../../src/features/policyEngine/policyCatalogModel.ts";
import { act, byTestId, load, text } from "./settingsRenderHarness.mjs";

for (const locale of ["en", "de"]) {
  const window = { localStorage: { getItem: () => locale } };
  test(`The history table names its action column for screen readers (${locale})`, () => {
    const { BackupHistoryTable } = load("admin/components/BackupHistoryTable.tsx", { window });
    let view;
    act(() => { view = TestRenderer.create(createElement(BackupHistoryTable, { history: [], failed: false })); });
    const header = view.root.findAllByType("th").at(-1);
    assert.equal(header.props.scope, "col");
    assert.equal(text(header), locale === "de" ? "Aktionen" : "Actions");
    act(() => view.unmount());
  });

  test(`Policy selectors have persistent names independent of selected values (${locale})`, () => {
    const { PolicyList } = load("admin/components/policyEngine/PolicyList.tsx", { window });
    const props = {
      view: { items: [] }, filters: NO_FILTERS, groups: [], entities: { workspaces: [], namedConnections: [] },
    };
    let view;
    act(() => { view = TestRenderer.create(createElement(PolicyList, props)); });
    const labels = ["group", "status", "workspace"].map((key) =>
      byTestId(view, "policy-filter-" + key)[0].props["aria-label"]);
    assert.deepEqual(labels, locale === "de"
      ? ["Nach Aktionsgruppe filtern", "Nach Status filtern", "Nach Workspace filtern"]
      : ["Filter by action group", "Filter by status", "Filter by workspace"]);
    act(() => view.unmount());
  });

  test(`Daily spend exposes named values and an equivalent table (${locale})`, () => {
    const { SpendTrend } = load("admin/components/observability/SpendTrend.tsx", { window });
    const days = [{ day: "2025-01-01", spend: 0 }, { day: "2025-01-02", spend: 7 }];
    let view;
    act(() => { view = TestRenderer.create(createElement(SpendTrend, { days })); });
    const chart = view.root.findByProps({ role: "group" });
    assert.match(chart.props["aria-label"], locale === "de" ? /Tägliche Kosten/ : /Daily spend/);
    const bars = chart.findAllByProps({ role: "img" });
    assert.equal(bars.length, days.length);
    const labels = bars.map((bar) => bar.props["aria-label"]);
    act(() => view.root.findByType("button").props.onClick());
    const rows = view.root.findByType("tbody").findAllByType("tr");
    assert.deepEqual(labels,
      rows.map((row) => row.findAllByType("td").map(text).join(" · ")));
    act(() => view.unmount());
  });
}

test("Template titles are sections directly below the page title", () => {
  const { TemplateCard } = load("admin/components/policyEngine/PolicyTemplates.tsx");
  const template = { label: "Template", tags: [], id: "test" };
  let view;
  act(() => { view = TestRenderer.create(createElement(TemplateCard, { template, actionLabels: [] })); });
  assert.equal(text(view.root.findByType("h2")), template.label);
  act(() => view.unmount());
});
