// Run: node --import ./tests/unit/register-ts.mjs --test tests/unit/knowledgeSourcesRefreshLocale.test.mjs
//
// Knowledge › Sources: each row has a refresh icon named after its source, for authors only and only where a sync can
// start; a sync from the list keeps the list in view. The page follows the chosen language, open notices included,
// and leaves names, keys and scopes as they are. Requests are stubs; names invented.
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import vm from "node:vm";
import { createRequire } from "node:module";
import { fileURLToPath } from "node:url";
import { test } from "node:test";
import { createElement } from "react";
import TestRenderer from "react-test-renderer";
import { REASON_DE } from "../../src/admin/components/workspaceKnowledge/sources/sourceReasonsDe.ts";

const require = createRequire(import.meta.url);
const ts = require("typescript");
const { act } = TestRenderer;
globalThis.IS_REACT_ACT_ENVIRONMENT = true;

const SRC = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../../src");
const text = (node) => (typeof node === "string" ? node : (node.children || []).map(text).join(""));
const byTestId = (view, id) => view.root.findAll((node) => typeof node.type === "string" && node.props["data-testid"] === id);
const row = (view, key) => view.root.find((node) => node.type === "tr" && node.props["data-row-key"] === key);
const refreshIn = (view, key) => row(view, key).findAll((node) => node.type === "button" && node.props["data-testid"] === "source-refresh");

const source = (over = {}) => ({
  connector_key: "jira-shop", kind: "jira", state: "active", running: false, products: [], version: null,
  max_items_per_run: 100, scope: { project_keys: ["ORDERS"] }, schedule: { enabled: true, interval_minutes: 15, next_run_at: null },
  cursor: { pass_number: 3, token: null, pass_started_at: null, completed_passes: 2, last_completed_at: "2026-11-01T09:00:00Z" },
  last_run: { id: "r1", state: "completed", reason: null, report: { created: 1 }, started_at: "2026-11-01T09:58:00Z", finished_at: "2026-11-01T10:00:00Z" },
  served_items: 930, ...over,
});
const SNAPSHOT = source({
  connector_key: "repo-orders", kind: "git_repository", scope: { fetch_mode: "local_snapshot", remote: "https://git.example.test/orders.git" },
  schedule: { enabled: false, interval_minutes: 360, next_run_at: null }, last_run: null, served_items: 1,
});

function loader(extra) {
  const cache = new Map();
  const loadFile = (file) => {
    if (cache.has(file)) return cache.get(file).exports;
    const output = ts.transpileModule(fs.readFileSync(file, "utf8"), {
      compilerOptions: { module: ts.ModuleKind.CommonJS, jsx: ts.JsxEmit.ReactJSX, esModuleInterop: true },
    }).outputText;
    const module = { exports: {} };
    cache.set(file, module);
    vm.runInNewContext(output, {
      module, exports: module.exports, console, Date, URL, URLSearchParams, Error, Intl, ...extra,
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

// The panel over a stubbed API; a sync stays open until the test answers it with finishRun(status, body).
async function mount(connectors, { mayAuthor = true } = {}) {
  const calls = [];
  let answerRun = null;
  const answer = (status, body) => ({ ok: status < 400, status, statusText: "", json: async () => body });
  const fetch = async (url, init = {}) => {
    const method = init.method ?? "GET";
    calls.push(`${method} ${String(url).replace(/^.*\/connectors/, "")}`);
    if (method === "POST") return new Promise((resolve) => { answerRun = (status, body) => resolve(answer(status, body)); });
    if (String(url).endsWith("/runs/last")) return answer(200, { connector_key: "jira-shop", run: source().last_run });
    return answer(200, { connectors, may_author: mayAuthor, knowledge: { state: "ready" }, instance_scheduler_enabled: true });
  };
  const events = { addEventListener() {}, removeEventListener() {} };
  const load = loader({ fetch, document: events, window: { ...events, innerWidth: 1400 } });
  const { KnowledgeConnectorsPanel } = load("admin/components/workspaceKnowledge/KnowledgeConnectorsPanel.tsx");
  const { setLocale } = load("i18n/index.ts");
  let view;
  await act(async () => {
    view = TestRenderer.create(createElement(KnowledgeConnectorsPanel, { workspaceId: "ws-1" }),
      { createNodeMock: () => ({ focus() {}, querySelectorAll: () => [] }) });
  });
  await act(async () => {});
  return {
    view, calls,
    posts: () => calls.filter((call) => call.startsWith("POST")),
    speak: (locale) => act(() => setLocale(locale)),
    finishRun: async (status, body) => {
      await act(async () => answerRun(status, body));
      await act(async () => {});
    },
  };
}

test("the refresh icon is named after its source, syncs once and keeps the list in view", async () => {
  const page = await mount([source(), source({ connector_key: "jira-docs" })]);
  const [refresh] = refreshIn(page.view, "jira-shop");
  assert.equal(refresh.props["aria-label"], "Sync jira-shop now");
  assert.equal(refresh.props.title, "Sync jira-shop now", "the same name for the pointer");
  assert.equal(refresh.findByType("svg").props["aria-hidden"], "true");
  await act(async () => refresh.props.onClick());
  assert.deepEqual(page.posts(), ["POST /jira-shop/runs"]);

  const [syncing] = refreshIn(page.view, "jira-shop");
  assert.deepEqual([syncing.props["aria-label"], syncing.props["aria-busy"], syncing.props["aria-disabled"]], ["Syncing jira-shop…", true, true]);
  assert.equal(syncing.props.disabled, undefined, "it keeps the keyboard focus while it syncs");
  const [waiting] = refreshIn(page.view, "jira-docs");
  assert.equal(waiting.props["aria-label"], "Sync jira-docs: wait for the current action");
  await act(async () => { syncing.props.onClick(); waiting.props.onClick(); });
  assert.equal(page.posts().length, 1, "no second sync meanwhile");

  await page.finishRun(200, source().last_run);
  assert.match(text(byTestId(page.view, "sources-message")[0]), /^jira-shop: The run completed a full pass\./);
  assert.equal(byTestId(page.view, "source-panel").length, 0, "the detail opens only on request");
  assert.equal(page.calls.some((call) => call.endsWith("/runs/last")), false);
  assert.equal(refreshIn(page.view, "jira-shop")[0].props["aria-label"], "Sync jira-shop now");

  const dismiss = byTestId(page.view, "sources-message")[0].findByType("button");
  act(() => dismiss.props.onClick());
  assert.equal(byTestId(page.view, "sources-message").length, 0);
  act(() => page.view.unmount());
});

test("a paused or running source says why it cannot sync; readers and launcher snapshots get no refresh", async () => {
  const connectors = [source({ state: "paused" }), source({ connector_key: "jira-docs", running: true }), SNAPSHOT];
  const author = await mount(connectors);
  const [paused] = refreshIn(author.view, "jira-shop");
  const [running] = refreshIn(author.view, "jira-docs");
  assert.equal(paused.props["aria-label"], "Sync jira-shop: resume the source first");
  assert.equal(running.props["aria-label"], "Syncing jira-docs…");
  await act(async () => { paused.props.onClick(); running.props.onClick(); });
  assert.deepEqual(author.posts(), []);
  assert.equal(refreshIn(author.view, "repo-orders").length, 0, "only the launcher updates a snapshot");
  act(() => author.view.unmount());

  const reader = await mount([source()], { mayAuthor: false });
  assert.equal(byTestId(reader.view, "source-refresh").length, 0);
  await act(async () => row(reader.view, "jira-shop").props.onClick());
  assert.equal(byTestId(reader.view, "source-panel").length, 1, "a reader still opens the detail");
  assert.equal(byTestId(reader.view, "source-sync-now").length, 0);
  act(() => reader.view.unmount());
});

test("the list and the open detail follow the language both ways; names and scopes stay", async () => {
  const page = await mount([source(), source({ connector_key: "jira-docs", state: "paused" })]);
  const headers = () => page.view.root.findAll((node) => node.type === "th").map(text).slice(0, 6);
  const states = () => byTestId(page.view, "knowledge-source-state").map(text);
  const english = ["Source", "State", "Last sync", "Kind", "Reads", "Items"];
  assert.deepEqual(headers(), english);
  page.speak("de");
  assert.deepEqual(headers(), ["Quelle", "Status", "Letzte Synchronisierung", "Art", "Liest", "Elemente"]);
  assert.deepEqual(states(), ["Aktuell", "Pausiert"]);
  assert.equal(refreshIn(page.view, "jira-shop")[0].props["aria-label"], "jira-shop jetzt synchronisieren");
  const shop = text(row(page.view, "jira-shop"));
  assert.match(shop, /^jira-shop/);
  assert.match(shop, /ORDERS/);
  assert.match(shop, /alle 15 Min\./);
  assert.match(shop, /930 Vorgänge/);

  // The filter compares states, not their words, so it survives the change of language.
  act(() => byTestId(page.view, "sources-filter-state")[0].props.onChange({ target: { value: "Paused" } }));
  assert.deepEqual(states(), ["Pausiert"]);
  page.speak("en");
  assert.deepEqual(states(), ["Paused"]);
  assert.deepEqual(headers(), english);

  await act(async () => row(page.view, "jira-docs").props.onClick());
  const tabs = () => byTestId(page.view, "source-panel")[0].findAll((node) => node.props.role === "tab").map(text);
  assert.deepEqual(tabs(), ["Overview", "Setup", "Runs", "Freshness"]);
  page.speak("de");
  assert.deepEqual(tabs(), ["Übersicht", "Einrichtung", "Läufe", "Aktualität"]);
  act(() => byTestId(page.view, "source-panel-close")[0].props.onClick());
  assert.equal(byTestId(page.view, "source-panel").length, 0);
  act(() => page.view.unmount());
});

test("an open notice follows the language, for a result and for a refusal", async () => {
  const page = await mount([source()]);
  const notice = () => text(byTestId(page.view, "sources-message")[0]);
  await act(async () => refreshIn(page.view, "jira-shop")[0].props.onClick());
  await page.finishRun(200, source().last_run);
  page.speak("de");
  assert.match(notice(), /^jira-shop: Der Lauf hat einen vollständigen Durchlauf abgeschlossen\./);

  await act(async () => refreshIn(page.view, "jira-shop")[0].props.onClick());
  await page.finishRun(409, { detail: { state: "refused", reason: "run_in_progress" } });
  assert.match(notice(), /für diese Quelle läuft bereits eine Synchronisierung/);
  page.speak("en");
  assert.match(notice(), /a run of this connector is already in progress/);
  assert.equal(refreshIn(page.view, "jira-shop")[0].props["aria-disabled"], false, "it can be tried again");
  act(() => page.view.unmount());
});

test("every fixed English reason code has German words", () => {
  const codes = (file, table) => {
    const content = fs.readFileSync(path.join(SRC, "features/workspaceKnowledge", file), "utf8");
    const block = content.match(new RegExp(`const ${table}: Record<string, \\w+> = \\{\\n([\\s\\S]*?)\\n\\};`))?.[1] ?? "";
    const found = [...block.matchAll(/^ {2}([a-z_]+):/gm)].map((match) => match[1]);
    assert.ok(found.length > 1, `${file}: ${table} was read`);
    return found;
  };
  const all = [
    ...codes("connectorReasons.ts", "REASON_TEXT"), ...codes("jiraReleasesContract.ts", "RELEASE_CODE_TEXT"),
    ...codes("../../features/providers/confluence/pageTree.ts", "PAGE_TREE_REASON_TEXT"),
    ...codes("rest/restSourceRefusals.ts", "CODE_WORDS"), ...codes("rest/restSourceRefusals.ts", "REASON_WORDS"),
  ];
  assert.deepEqual(all.filter((code) => !REASON_DE[code]), []);
});
