// Run: node --import ./tests/unit/register-ts.mjs --test tests/unit/phase20work.test.mjs
//
// Phase 20.05, Work: from an item to the right run and decision and back to the same place. Requests are stubs.
import assert from "node:assert/strict";

import fs from "node:fs";

import { createRequire } from "node:module";

import path from "node:path";

import vm from "node:vm";

import { afterEach, test } from "node:test";

import { createElement } from "react";

import TestRenderer from "react-test-renderer";

import { readWorkFilters, storeWorkFilters } from "../../src/chat/work/workFilterMemory.ts";

import { restoreWorkPosition } from "../../src/chat/work/workReturn.ts";

import { attentionFirst, stillReason } from "../../src/chat/work/workItemAttention.ts";

import { runNextStep, runsNeedingYouFirst } from "../../src/chat/work/workItemRunsModel.ts";

import { nextReviewPlanId, oldestPlansFirst } from "../../src/chat/work/workPlanListModel.ts";

import { repositoryImpactRows } from "../../src/chat/work/workRepositoryImpact.ts";

import { problemIntakesFirst } from "../../src/chat/work/intake/workIntakeModel.ts";

import { feedbackFilesFirst } from "../../src/chat/coding/codingReviewWorkspaceModel.ts";

import { EMPTY_WORK_FILTERS } from "../../src/chat/work/workUtils.ts";

import { SRC, button, byTestId, load as loadModule, server, text } from "./workCodingSupport.mjs";

import { load as loadStubbed } from "./renderGuardHarness.mjs";

const require = createRequire(import.meta.url);

const ts = require("typescript");

const { act } = TestRenderer;

const load = (relative, extra = {}) => loadModule(relative, { performance, ...extra });

globalThis.IS_REACT_ACT_ENVIRONMENT = true;

const flush = () => act(async () => { for (let i = 0; i < 3; i += 1) await new Promise((resolve) => setImmediate(resolve)); });

async function mount(component, props) {
  let view;
  await act(async () => { view = TestRenderer.create(createElement(component, props)); });
  await flush();
  return view;
}

afterEach(() => { delete globalThis.window; delete globalThis.document; });

const item = (id, extra = {}) => ({ id, source_key: id.toUpperCase(), title: `Title ${id}`, source_type: "platform", source_instance: "octryx",
  work_state: "development", sync_state: "unchanged", labels: [], ...extra });

const blockedBy = (...reasons) => ({ requested: true, can_start: false, mode: "blocked", trigger_label: "", trigger_labels: [], matched_labels: [],
  blocking_reasons: reasons, review_reasons: [], reason_codes: [], policy_source: "" });

const run = (id, status, extra = {}) => ({ id, title: `Run ${id}`, workflow_key: "deliver", workflow_kind: "delivery", status, waiting_kind: null,
  pause_reason: null, outcome: null, session_id: `session-${id}`, updated_at: null, ...extra });

// ---- Work items: filters, order, reason, return ------------------------------------------------

function storage() {
  const values = new Map();
  return { getItem: (key) => values.get(key) ?? null, setItem: (key, value) => values.set(key, value), removeItem: (key) => values.delete(key), values };
}

function fakePage(entries, scrollTop = 0) {
  const focused = [];
  const body = { scrollTop, contains: (node) => entries.includes(node) };
  const nodes = entries.map((entry) => Object.assign(entry, { getAttribute: (name) => entry.attributes[name] ?? null,
    focus: () => focused.push(entry.name) }));
  return { focused, body, root: { activeElement: null, querySelector: () => body, querySelectorAll: () => nodes } };
}

const POINT = { itemId: "b", planId: null, scrollTop: 340 };

// ---- Plans -------------------------------------------------------------------------------------

const plan = (id, updated_at) => ({ id, work_item_id: `i-${id}`, version: 1, status: "ready_for_review", title: `Plan ${id}`, open_questions_count: 0,
  plan_type: null, created_by_name: "Planner", created_at: updated_at, updated_at, decided_at: null,
  work_item: { id: `i-${id}`, source_key: id.toUpperCase(), title: `Item ${id}` } });

// ---- Intake ------------------------------------------------------------------------------------

const intake = (id, extra = {}) => ({ id, name: `Intake ${id}`, source_type: "jira", is_active: true, connection: { id: "c", name: "tracker", available: true },
  what: { project_keys: ["PRJ"] }, schedule: { preset: "hourly", cron: null }, automation_mode: null, automation_labels: [], items: 1,
  last_run_at: null, last_run_status: "completed", sync_mode: null, effective_sync_mode: null, workflow_sync_mode: null, ...extra });

// ---- Code impact -------------------------------------------------------------------------------

const unit = (id, extra = {}) => ({ id, work_item_id: "a", repository_name: `repo-${id}`, branch_name: `feature/${id}`, scope: "", expected_paths: [],
  validation_commands: ["run tests"], reviewer_policy: { owners: ["team"] }, pr_link: "https://scm.test/pr/1", dependency_order: 0, status: "planned",
  missing_profile_fields: [], ...extra });

// Like codingReviewDecision.test.mjs: the editor package is a bare import and the model spreads a Set (ES2020).
function loadCoding(entry, stubs) {
  const cache = new Map();
  const loadFile = (file) => {
    if (cache.has(file)) return cache.get(file).exports;
    const output = ts.transpileModule(fs.readFileSync(file, "utf8"), {
      compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2020, jsx: ts.JsxEmit.ReactJSX, esModuleInterop: true },
    }).outputText;
    const module = { exports: {} };
    cache.set(file, module);
    vm.runInNewContext(output, { module, exports: module.exports, console, Error, require: (name) => {
      if (name.endsWith(".css")) return {};
      const stub = Object.keys(stubs).find((suffix) => name.endsWith(suffix));
      if (stub) return stubs[stub];
      const base = path.resolve(path.dirname(file), name);
      const found = name.startsWith(".") ? [".tsx", ".ts"].find((ext) => fs.existsSync(base + ext)) : null;
      return found ? loadFile(base + found) : require(name);
    } });
    return module.exports;
  };
  return loadFile(path.join(SRC, "chat/coding", entry));
}

export { assert, test, createElement, TestRenderer, readWorkFilters, storeWorkFilters, restoreWorkPosition, attentionFirst, stillReason, runNextStep, runsNeedingYouFirst, nextReviewPlanId, oldestPlansFirst, repositoryImpactRows, problemIntakesFirst, feedbackFilesFirst, EMPTY_WORK_FILTERS, button, byTestId, load, server, text, loadStubbed, act, flush, mount, item, blockedBy, run, storage, fakePage, POINT, plan, intake, unit, loadCoding };
