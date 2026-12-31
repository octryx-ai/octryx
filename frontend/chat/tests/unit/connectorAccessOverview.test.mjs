// Run: node --import ./tests/unit/register-ts.mjs --test tests/unit/connectorAccessOverview.test.mjs
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import vm from "node:vm";
import { createRequire } from "node:module";
import { fileURLToPath } from "node:url";
import { test } from "node:test";
import { createElement } from "react";
import TestRenderer from "react-test-renderer";
import { accessSummary, affectedSources, connectorAccess } from "../../src/features/workspaceKnowledge/access/connectorAccess.ts";
import { countText, findingDetail, summaryText } from "../../src/features/workspaceKnowledge/access/connectorAccessText.ts";

const require = createRequire(import.meta.url);
const ts = require("typescript");
const { act } = TestRenderer;
globalThis.IS_REACT_ACT_ENVIRONMENT = true;
const SRC = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../../src");

const run = (report, over = {}) => ({
  id: "r", state: "completed", reason: null, report, started_at: "2026-11-01T09:00:00Z", finished_at: "2026-11-01T10:00:00Z", ...over,
});
const CLEAN = { created: 1, skipped: 0, failed: 0, skipped_reasons: {} };
const source = (key, lastRun, over = {}) => ({
  connector_key: key, kind: "confluence", state: "active", running: false, products: [], version: null, max_items_per_run: 100,
  scope: { spaces: ["DOCS"] }, served_items: 5, last_run: lastRun,
  cursor: { pass_number: 1, token: null, pass_started_at: null, completed_passes: 1, last_completed_at: "2026-11-01T10:00:00Z" }, ...over,
});
const NEVER = { cursor: { pass_number: 0, token: null, pass_started_at: null, completed_passes: 0, last_completed_at: null }, served_items: undefined };

test("withheld and failed permission checks are separate counts that never overlap", () => {
  const both = connectorAccess(source("a", run({ withheld: 5, withheld_reasons: { restricted_acl: 3, acl_unresolved: 2 } })));
  assert.deepEqual([both.withheld, both.unresolved], [{ value: 3, atLeast: false }, { value: 2, atLeast: false }]);
  assert.deepEqual(both.findings, ["unresolved", "withheld"]);
  const skipped = connectorAccess(source("a", run({ skipped: 2, skipped_reasons: { restricted_acl: 2 } })));
  assert.deepEqual(skipped.findings, ["withheld"]);
  const onlyUnresolved = connectorAccess(source("a", run({ withheld: 1, withheld_reasons: { acl_unresolved: 1 } })));
  assert.deepEqual([onlyUnresolved.findings, onlyUnresolved.withheld.value], [["unresolved"], 0]);
});

test("a reported zero has no finding; a missing count is unknown", () => {
  const zero = connectorAccess(source("a", run(CLEAN)));
  assert.deepEqual([zero.findings, zero.withheld, zero.unresolved], [[], { value: 0, atLeast: false }, { value: 0, atLeast: false }]);
  const missing = connectorAccess(source("a", run({ created: 1 })));
  assert.deepEqual([missing.findings, missing.withheld, missing.unresolved], [["unreported"], null, null]);
  assert.deepEqual([countText("en", zero.withheld), countText("en", null), countText("de", null)], ["0", "Not reported", "Nicht gemeldet"]);
  const never = connectorAccess(source("a", null, NEVER));
  assert.deepEqual([never.findings, never.neverSynced, never.served], [["unreported"], true, null]);
});

test("an incomplete sync makes counts lower bounds, whatever stopped it", () => {
  const cases = [
    [source("a", run(CLEAN, { state: "budget_exhausted" })), "open"],
    [source("a", run({ ...CLEAN, pass_completed: false })), "open"],
    [source("a", run(CLEAN), { cursor: { ...source("x", null).cursor, pass_started_at: "2026-11-02T10:00:00Z" } }), "open"],
    [source("a", run(CLEAN, { state: "failed", reason: "source_unavailable" })), "failed"],
    [source("a", run({ ...CLEAN, failed: 1 }, { outcomes: [{ external_id: "1", title: null, outcome: "failed", reason: "limit_exceeded" }] })), "items"],
  ];
  for (const [connector, cause] of cases) {
    const row = connectorAccess(connector);
    assert.equal(row.incomplete, cause);
    assert.ok(row.findings.includes("incomplete"));
    assert.equal(countText("en", row.withheld), "0 so far");
  }
  const failed = connectorAccess(cases[3][0]);
  assert.equal(findingDetail("en", failed, "incomplete", () => "the source is down"), "The last sync failed: the source is down.");
});

test("failures without a reason are not read as zero permission failures; logged ones count as a lower bound", () => {
  assert.equal(connectorAccess(source("a", run({ ...CLEAN, failed: 3 }))).unresolved, null);
  const outcomes = [{ external_id: "1", title: null, outcome: "failed", reason: "acl_unresolved" }];
  assert.deepEqual(connectorAccess(source("a", run({ ...CLEAN, failed: 3 }, { outcomes }))).unresolved, { value: 1, atLeast: true });
});

test("a source that holds items back without a count is withheld and not reported", () => {
  const row = connectorAccess(source("a", run({ created: 0 }), { kind: "custom_rest", acl: { acl_enforced: false, restricted_items_withheld: true } }));
  assert.deepEqual([row.findings, row.withheld, row.enforced], [["withheld", "unreported"], null, false]);
});

test("totals add only what was reported, and the summary has no percentage", () => {
  const rows = [source("clean", run(CLEAN)), source("silent", run({ created: 1 })),
    source("held", run({ skipped_reasons: { restricted_acl: 2 } })), source("broken", run({ skipped_reasons: { acl_unresolved: 4 } }))].map(connectorAccess);
  const summary = accessSummary(rows);
  assert.deepEqual([summary.affected, summary.withheld, summary.unresolved], [3, { value: 2, atLeast: true }, { value: 4, atLeast: true }]);
  assert.equal(accessSummary([rows[1]]).withheld, null, "all silent: unknown, not zero");
  assert.deepEqual(affectedSources(rows, null).map((row) => row.connector.connector_key), ["broken", "held", "silent"]);
  assert.deepEqual(affectedSources(rows, "withheld").map((row) => row.connector.connector_key), ["held"]);
  for (const locale of ["en", "de"]) assert.doesNotMatch(summaryText(locale, summary), /%|percent|Prozent/);
});

function loader() {
  const cache = new Map();
  const loadFile = (file) => {
    if (cache.has(file)) return cache.get(file).exports;
    const output = ts.transpileModule(fs.readFileSync(file, "utf8"), {
      compilerOptions: { module: ts.ModuleKind.CommonJS, jsx: ts.JsxEmit.ReactJSX, esModuleInterop: true },
    }).outputText;
    const module = { exports: {} };
    cache.set(file, module);
    vm.runInNewContext(output, {
      module, exports: module.exports, console, Date, URL, URLSearchParams, Error, Intl,
      require: (name) => {
        if (name.endsWith(".css")) return {};
        if (name.startsWith(".")) {
          const base = path.resolve(path.dirname(file), name);
          for (const ext of [".tsx", ".ts"]) if (fs.existsSync(base + ext)) return loadFile(base + ext);
        }
        return require(name);
      },
    });
    return module.exports;
  };
  return (relative) => loadFile(path.join(SRC, relative));
}

const words = (node) => (typeof node === "string" ? node : (node.children || []).map(words).join(""));

function mount(props) {
  const load = loader();
  const { ConnectorAccessOverview } = load("features/workspaceKnowledge/access/ConnectorAccessOverview.tsx");
  const { setLocale } = load("i18n/index.ts");
  const calls = [];
  const element = (over = {}) => createElement(ConnectorAccessOverview, {
    workspaceId: "ws-1", mayAuthor: true, verifyState: () => "ready",
    onOpen: (item) => calls.push(`open ${item.connector_key}`), onVerify: (item) => calls.push(`verify ${item.connector_key}`), ...props, ...over,
  });
  let view;
  act(() => { view = TestRenderer.create(element()); });
  return {
    view, calls,
    update: (over) => act(() => view.update(element(over))),
    speak: (locale) => act(() => setLocale(locale)),
    find: (id) => view.root.findAll((node) => typeof node.type === "string" && node.props["data-testid"] === id),
    keys: () => view.root.findAll((node) => node.type === "tr" && node.props["data-row-key"])
      .map((node) => node.props["data-row-key"].replace(/^access:/, "")),
  };
}

const HELD = source("held", run({ skipped: 1, skipped_reasons: { restricted_acl: 1 }, acl_enforced: false }, {
  outcomes: [{ external_id: "secret-id", title: "Secret title", outcome: "skipped", reason: "restricted_acl" }],
}));
const BROKEN = source("broken", run({ withheld: 2, withheld_reasons: { acl_unresolved: 2 } }));

test("rendered: nothing without the authoring role", () => {
  const page = mount({ connectors: [HELD], mayAuthor: false, isPlatformAdmin: true });
  assert.equal(page.view.toJSON(), null);
  page.update({ mayAuthor: undefined });
  assert.equal(page.view.toJSON(), null, "an unreported role fails closed");
  act(() => page.view.unmount());
});

test("rendered: filter, open and check act on the affected source and never show an item", () => {
  const page = mount({ connectors: [source("clean", run(CLEAN)), HELD, BROKEN] });
  assert.deepEqual(page.keys(), ["broken", "held"]);
  assert.doesNotMatch(JSON.stringify(page.view.toJSON()), /Secret title|secret-id/);
  act(() => page.find("access-filter-withheld")[0].props.onClick());
  assert.deepEqual(page.keys(), ["held"]);
  assert.equal(page.find("access-filter-withheld")[0].props["aria-pressed"], true);
  assert.equal(page.find("access-filter-incomplete")[0].props.disabled, true);
  act(() => page.find("access-open")[0].props.onClick());
  act(() => page.find("access-verify")[0].props.onClick());
  assert.deepEqual(page.calls, ["open held", "verify held"]);
  act(() => page.find("access-filter-withheld")[0].props.onClick());
  assert.deepEqual(page.keys(), ["broken", "held"]);
  act(() => page.view.unmount());
});

test("rendered: a check starts only when the page allows a sync", () => {
  const page = mount({ connectors: [HELD] });
  for (const state of ["syncing", "paused", "busy"]) {
    page.update({ verifyState: () => state });
    const [button] = page.find("access-verify");
    assert.equal(button.props["aria-disabled"], true, state);
    act(() => button.props.onClick());
  }
  assert.deepEqual(page.calls, []);
  page.update({ verifyState: () => "unsupported" });
  assert.equal(page.find("access-verify").length, 0);
  act(() => page.view.unmount());
});

test("rendered: only a platform admin gets the link to the source-permissions switch", () => {
  const page = mount({ connectors: [HELD] });
  assert.equal(page.find("access-acl-link").length, 0);
  page.update({ isPlatformAdmin: true });
  assert.match(page.find("access-acl-link")[0].props.href, /workspace_id=ws-1&source_acl=open$/);
  act(() => page.view.unmount());
});

test("rendered: English by default, German on request; all clear only when every source reported", () => {
  const page = mount({ connectors: [HELD] });
  assert.equal(words(page.find("access-summary")[0]), "1 of 1 source has access findings.");
  assert.equal(page.find("access-verify")[0].props["aria-label"], "Check permissions: held");
  page.speak("de");
  assert.equal(words(page.find("access-summary")[0]), "1 von 1 Quelle mit Hinweisen zum Zugriff.");
  assert.equal(page.find("access-verify")[0].props["aria-label"], "Berechtigungen prüfen: held");
  page.speak("en");
  page.update({ connectors: [source("clean", run(CLEAN))] });
  assert.match(words(page.find("access-summary")[0]), /^Every source completed its last sync/);
  assert.equal(page.find("access-table").length, 0);
  act(() => page.view.unmount());
});
