// Run: node --import ./tests/unit/register-ts.mjs --test tests/unit/phase20sources.test.mjs
//
// Knowledge sources, ingestion, history and memory: what is searchable, where it comes from, why something does not
// work and what to do next. Every API call is a stub.
import assert from "node:assert/strict";

import fs from "node:fs";

import { test } from "node:test";

import { createElement } from "react";

import { act, byTestId, text, tick } from "./settingsRenderHarness.mjs";

import { all, createAsync, includesAll, noop, plain } from "./adminGuardRenderers.mjs";

import { loadStubbed } from "./adminGuardStubLoader.mjs";

import { button } from "./adminGuardTreeReaders.mjs";

import { stageOfRevision, stageOfUpload, uploadSteps } from "../../src/chat/knowledge/uploadProgress.ts";

import { memoryRows } from "../../src/admin/components/workspaceKnowledge/memoryRows.ts";

import { packageReadiness, sortPackages } from "../../src/admin/components/workspaceKnowledge/packageListModel.ts";

import { bindNote, inertReason } from "../../src/admin/components/workspaceKnowledge/bindingModel.ts";

const PANELS = "admin/components/workspaceKnowledge";

const alerts = (view) => view.root.findAll((node) => typeof node.type === "string" && node.props.role === "alert").map(text);

const press = async (view, label) => {
  const found = button(view, label);
  assert.ok(found, `button "${label}"`);
  await act(async () => { found.props.onClick(); });
  await tick();
};

const submit = async (form) => {
  await act(async () => { form.props.onSubmit({ preventDefault: noop }); });
  await tick();
};

const type = (node, value) => act(() => { node.props.onChange({ target: { value } }); });

const SOURCE = { source_id: "s1", source_key: "guide", display_title: "Guide", revision_count: 2, latest_revision_ordinal: 2 };

async function mountDocuments(patch = {}) {
  const revision = { revision_id: "r2", revision_ordinal: 2, state: "registered", span_count: 0, media_type: "text/plain", byte_size: 1 };
  const timers = [];
  const api = {
    sourcePage: async () => ({ sources: [SOURCE], projection_backlog: {}, next_cursor: null }),
    sourceDetail: async () => ({ source_id: "s1", display_title: "Guide", revisions: [{ ...revision }] }),
    upload: async () => ({ source_id: "s1", revision_id: "r2", revision_ordinal: 2, span_count: 0, created: true, projection: "parsing" }),
    ...patch,
  };
  const { KnowledgeSourceInventory } = loadStubbed("chat/knowledge/KnowledgeSourceInventory.tsx", ["/KnowledgeDocumentPanel", "/ActionMenu"],
    { FormData, File, setTimeout: (run) => timers.push(run), clearTimeout: noop }, { "/workspaceKnowledgeApi": { workspaceKnowledgeApi: api } });
  const view = await createAsync(createElement(KnowledgeSourceInventory, { workspaceId: "w1", mayAuthor: true }));
  return { view, revision, timers };
}

const uploadForm = (view) => view.root.find((node) => node.type === "form" && node.props.className === "knowledge-upload-drawer__form");

const pick = (view, name) => act(() => {
  all(view, "input").find((node) => node.props.type === "file").props.onChange({ target: { files: [new File(["x"], name, { type: "text/plain" })] } });
});

// ---- Packages ------------------------------------------------------------------------------------

const doc = (id, state, source_state = "trusted") => ({ id, url: "https://docs.example/x", title: id, version: null, role: "reference",
  rationale: "", state, outcome: null, source_state, source_pattern: null });

const pkg = (id, documents, state = "proposed") => ({ id, topic: id, title: id, product: "demo", versions: ["1.0"], state, research: {}, documents });

// ---- Bindings ------------------------------------------------------------------------------------

const binding = (patch) => ({ id: "b1", workspace_id: "w2", workspace_name: "Library", products: [], state: "active", effective: "active",
  inert_reason: null, reason: "", created_at: null, revoked_at: null, ...patch });

const inert = binding({ effective: "inert", inert_reason: "classification_above_reader" });

// ---- Memory --------------------------------------------------------------------------------------

const memory = (id, created_at, patch = {}) => ({ id, kind: "memory", scope: "workspace", class: "decision", author_class: "human_stated",
  state: "confirmed", product: null, text: id, recorded_by: null, present_as: "from session of A", session_id: null, session_link: null,
  supersedes_id: null, created_at, expires_at: null, state_changed_at: null, may_change: true, ...patch });

export { assert, fs, test, createElement, act, byTestId, text, tick, all, createAsync, includesAll, noop, plain, loadStubbed, button, stageOfRevision, stageOfUpload, uploadSteps, memoryRows, packageReadiness, sortPackages, bindNote, inertReason, PANELS, alerts, press, submit, type, SOURCE, mountDocuments, uploadForm, pick, doc, pkg, binding, inert, memory };
