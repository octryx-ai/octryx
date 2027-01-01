// Shared helpers for the Code map tests: response builders and a loader that replaces only map/transport. Not a test file.
import fs from "node:fs";
import path from "node:path";
import vm from "node:vm";
import { createRequire } from "node:module";
import { fileURLToPath } from "node:url";
import { createElement } from "react";
import TestRenderer from "react-test-renderer";

const require = createRequire(import.meta.url);
const ts = require("typescript");
const { act } = TestRenderer;
const SRC = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../../src");
globalThis.IS_REACT_ACT_ENVIRONMENT = true;

export const REV_A = "a".repeat(40);
export const REV_B = "b".repeat(40);

export const repository = (id, extra = {}) => ({ id, name: `${id}-name`, state: "ready", run_id: `run-${id}`, revision: REV_A,
  revision_kind: "commit", warnings: [], recorded: null, loaded: null, counts: { nodes: 987, edges: 654 }, ...extra });

const coverage = (count) => ({ scope: "indexed_static_dependencies", repositories_requested: count, repositories_available: count,
  repositories_indexed: count, unavailable_repository_ids: [], skipped_repository_ids: [], unresolved_references: 0 });

export const summary = (workspaceId, repositories, extra = {}) => ({ workspace_id: workspaceId, status: "ready", repositories,
  totals: { repositories_counted: repositories.length, nodes: 987654, edges: 0 }, node_types: {}, relations: {},
  coverage: coverage(repositories.length), limits_reached: [], warnings: [], ...extra });

export const node = (id, repo, revision = REV_A, extra = {}) => ({ id, local_id: `local-${id}`, repository: repo, revision, external_id: null,
  node_type: "function", name: id, qualified_name: null, route_path: null, language: "python", path: `src/${id}.py`,
  line_start: 1, line_end: null, confidence: null, ...extra });

export const chain = (target, ids, relations, confidence, evidence) => ({ node_id: target.id, repository: target.repository,
  revision: target.revision, path: target.path, line: target.line_start, distance: relations.length, direct: relations.length === 1,
  node_ids: ids, edge_ids: ids.slice(1).map((id) => `edge-${id}`), relations, reference_lines: relations.map((_, index) => index + 7),
  confidence, evidence, test_candidate: false });

export const impact = (workspaceId, extra = {}) => ({ workspace_id: workspaceId, repository_id: "one", revision: REV_A, status: "ready",
  truncated: false, seed_ids: [], nodes: [], edges: [], paths: [], affected_files: [], test_candidates: [], candidates: [],
  repositories: [], coverage: coverage(2), limits: { depth: 3, max_nodes: 100 }, limits_reached: [], contract_link_count: 1,
  contract_warnings: [], warnings: [], warning_count: 0, ...extra });

/** api <- handler (same repository), api <- client <- page (another repository, over a declared contract). */
export function crossRepositoryImpact(workspaceId, extra = {}) {
  const api = node("api", "one");
  const handler = node("handler", "one");
  const client = node("client", "two", REV_B);
  const page = node("page", "two", REV_B);
  return impact(workspaceId, {
    seed_ids: ["api"], nodes: [api, handler, client, page],
    edges: [{ id: "edge-client", source_node_id: "client", target_node_id: "api", relation: "consumes", confidence: "declared", line: 7, path: "src/http.py" }],
    paths: [chain(client, ["api", "client"], ["consumes"], ["declared"], "candidate"),
      chain(handler, ["api", "handler"], ["calls"], ["EXTRACTED"], "static"),
      chain(page, ["api", "client", "page"], ["consumes", "calls"], ["declared", "unknown"], "candidate")],
    affected_files: [client, page, handler].map((item) => ({ repository: item.repository, revision: item.revision, path: item.path })),
    test_candidates: [{ node_id: "check", repository: "one", revision: REV_A, path: "tests/test_handler.py", line: 3, reason: "tested_by",
      source_node_id: "handler", edge_id: "t1", confidence: "EXTRACTED" }],
    ...extra,
  });
}

/** Records every request; the test answers each with `resolve` or `reject`. */
export function transport() {
  const lists = [];
  const impacts = [];
  const record = (calls, entry) => new Promise((resolve, reject) => { calls.push({ ...entry, resolve, reject }); });
  return { lists, impacts, module: {
    listGraph: (workspaceId, signal) => record(lists, { workspaceId, signal }),
    inspectImpact: (workspaceId, selection, signal) => record(impacts, { workspaceId, selection, signal }),
  } };
}

export function loadCodeMap(transportModule) {
  const cache = new Map();
  const loadFile = (file) => {
    if (cache.has(file)) return cache.get(file).exports;
    const output = ts.transpileModule(fs.readFileSync(file, "utf8"), {
      compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022, jsx: ts.JsxEmit.ReactJSX, esModuleInterop: true },
    }).outputText;
    const module = { exports: {} };
    cache.set(file, module);
    vm.runInThisContext(`(function (module, exports, require) {${output}\n})`, { filename: file })(module, module.exports, (name) => {
      if (name.endsWith(".css")) return {};
      if (name === "./transport") return transportModule;
      if (!name.startsWith(".")) return require(name);
      const base = path.resolve(path.dirname(file), name);
      return loadFile([".tsx", ".ts"].map((extension) => base + extension).find((candidate) => fs.existsSync(candidate)));
    });
    return module.exports;
  };
  return { CodeMap: loadFile(path.join(SRC, "chat/coding/map/CodeMap.tsx")).CodeMap, i18n: loadFile(path.join(SRC, "i18n/index.ts")) };
}

export const words = (item) => (typeof item === "string" ? item : (item.children ?? []).map(words).join(""));
export const buttonNamed = (view, label) => view.root.findAll((item) => item.type === "button" && words(item).trim() === label)[0];
export const byTestId = (view, id) => view.root.findAll((item) => typeof item.type === "string" && item.props["data-testid"] === id);
export const answer = (call, value) => act(async () => { call.resolve(value); });
export const click = (item) => act(async () => { item.props.onClick(); });

export async function mountCodeMap(CodeMap, workspaceId, review) {
  let view;
  let focusCount = 0;
  const createNodeMock = (node) => node.props.className === "code-map__result"
    ? { focus: () => { focusCount += 1; } } : null;
  await act(async () => { view = TestRenderer.create(createElement(CodeMap, { workspaceId, review }), { createNodeMock }); });
  return { view, resultFocusCount: () => focusCount, show: (id) => act(async () => { view.update(createElement(CodeMap, { workspaceId: id })); }),
    close: () => act(async () => { view.unmount(); }) };
}

export async function search(view, term) {
  await act(async () => { view.root.findByProps({ type: "search" }).props.onChange({ target: { value: term } }); });
  await act(async () => { view.root.findByType("form").props.onSubmit({ preventDefault() {} }); });
}

export { act };
