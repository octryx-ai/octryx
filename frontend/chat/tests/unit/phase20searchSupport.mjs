// Run: node --import ./tests/unit/register-ts.mjs --test tests/unit/phase20search.test.mjs
import assert from "node:assert/strict";

import fs from "node:fs";

import path from "node:path";

import vm from "node:vm";

import { createRequire } from "node:module";

import { test } from "node:test";

import { createElement } from "react";

import TestRenderer from "react-test-renderer";

import { act, byTestId, server, SRC, text, tick } from "./settingsRenderHarness.mjs";

import {
  entityLookupScope, exploreEntityHref, matchReason, relatedEntities, searchScopeText,
} from "../../src/features/workspaceKnowledge/knowledgeSearchPresenter.ts";

import { activeFacetCount, applyFacets, facetOptions, NO_FACETS } from "../../src/features/workspaceKnowledge/search/searchFacets.ts";

import { sourceState } from "../../src/features/workspaceKnowledge/sources/sourceState.ts";

import { readExploreState } from "../../src/chat/knowledge/explore/exploreModel.ts";

import { filterSources } from "../../src/admin/components/workspaceKnowledge/sources/sourceRowModel.ts";

import {
  lineageOf, readMemoryView, visibleMemories, withMemoryView,
} from "../../src/admin/components/workspaceKnowledge/memoryHistoryModel.ts";

const require = createRequire(import.meta.url);

const ts = require("typescript");

const events = { addEventListener() {}, removeEventListener() {}, dispatchEvent() {} };

// The shared harness compiles to ES5, where spreading a Set or Map yields nothing; these pages need the real target.
function load(relative, extra = {}) {
  const cache = new Map();
  const loadFile = (file) => {
    if (cache.has(file)) return cache.get(file).exports;
    const output = ts.transpileModule(fs.readFileSync(file, "utf8"), { fileName: file, compilerOptions: {
      module: ts.ModuleKind.CommonJS, jsx: ts.JsxEmit.ReactJSX, esModuleInterop: true, target: ts.ScriptTarget.ES2022,
    } }).outputText;
    const module = { exports: {} };
    cache.set(file, module);
    vm.runInNewContext(output, {
      module, exports: module.exports, console, Date, URL, URLSearchParams, Error, Intl, FormData, setTimeout, clearTimeout,
      setInterval, clearInterval, document: { ...events, activeElement: null, querySelector: () => null },
      window: { ...events, location: { origin: "http://localhost", search: "", href: "http://localhost/chat" },
        localStorage: { getItem: () => null, setItem() {} }, history: { state: null, replaceState() {} }, setTimeout: () => 0 },
      ...extra,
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
  return loadFile(path.join(SRC, relative));
}

const button = (view, label) => view.root.findAll((node) => node.type === "button" && text(node) === label)[0];

const press = (node) => act(async () => { await node.props.onClick(); });

const hit = (key, extra = {}) => ({
  evidence_key: key, text: `Rotate credentials ${key}.`, citation: "", source_title: `Doc ${key}`, source_url: null, products: [],
  version: null, kind: null, pages: null, section: null, found_by: ["lexical", "vector"], relevance: null, similarity: null, ...extra,
});

const fact = (subject, object, extra = {}) => ({
  fact: `${subject} requires ${object}`, relation: "REQUIRES", subject, object, version: "2.0", citation: "Guide, rev 1",
  source_title: "Guide", source_url: null, section: null, ...extra,
});

async function mountSearch(answers, props = {}) {
  const srv = server((call) => {
    if (call.url.endsWith("/search")) return answers.search(call);
    if (call.url.endsWith("/changes")) return answers.changes(call);
    if (call.url.endsWith("/answer")) return { status: 200, body: { state: "no_answer" } };
    return { status: 200, body: {} };
  });
  const { KnowledgeSearchPanel } = load("admin/components/workspaceKnowledge/KnowledgeSearchPanel.tsx", { fetch: srv.fetch });
  let view;
  await act(async () => {
    view = TestRenderer.create(createElement(KnowledgeSearchPanel, { workspaceId: "w1", showOverview: false, ...props }));
  });
  await tick();
  const input = () => view.root.findByProps({ type: "text" });
  const type = (value) => act(() => input().props.onChange({ target: { value } }));
  const submit = async () => {
    await act(async () => { view.root.findByType("form").props.onSubmit({ preventDefault() {} }); });
    await tick();
  };
  const searches = () => srv.calls.filter((call) => call.url.endsWith("/search")).map((call) => call.body);
  return { view, srv, input, type, submit, searches };
}

const connector = (key, extra = {}) => ({
  connector_key: key, kind: "jira", state: "active", running: false, products: [], version: null, max_items_per_run: 100,
  scope: { project_keys: ["OPS"] }, schedule: { enabled: true, interval_minutes: 60, next_run_at: null },
  cursor: { pass_number: 1, token: null, pass_started_at: null, completed_passes: 1, last_completed_at: "2026-12-01T09:00:00Z" },
  last_run: { id: "r", state: "completed", reason: null, report: { created: 1 }, started_at: null, finished_at: "2026-12-01T09:00:00Z" }, ...extra,
});

const run = (state, report, outcomes) => ({ ...connector("x").last_run, state, report, outcomes });

const website = (id, state, extra = {}) => ({ id, scope: "workspace", pattern: `${id}.example.org`, products: [], state, origin: "agent",
  reason: "", evidence_url: null, decided_at: null, created_at: null, ...extra });

const memory = (id, extra = {}) => ({ id, kind: "memory", scope: "workspace", class: "team_decision", author_class: "human_stated",
  state: "confirmed", product: null, text: `Decision ${id}`, recorded_by: "Member", present_as: "from session", session_id: null,
  session_link: null, supersedes_id: null, created_at: null, expires_at: null, state_changed_at: null, may_change: false, ...extra });

export { assert, test, createElement, TestRenderer, act, byTestId, server, text, tick, entityLookupScope, exploreEntityHref, matchReason, relatedEntities, searchScopeText, activeFacetCount, applyFacets, facetOptions, NO_FACETS, sourceState, readExploreState, filterSources, lineageOf, readMemoryView, visibleMemories, withMemoryView, load, button, press, hit, fact, mountSearch, connector, run, website, memory };
