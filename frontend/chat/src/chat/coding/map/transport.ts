import type { SystemGraph } from "./SystemMap";
import { readJson } from "../../../features/format/adminPanelHelpers";
import { keyOf } from "../changes/reviewScope";
import type { ChangeImpact, CodeLocation, WorkspaceSummary, ImpactSelection, WorkspaceImpact } from "./api";
import { readInsights } from "./changeRationale";
import { mergeImpacts } from "./wholeChangeImpact";

/** The service accepts this many files per request. */
export const FILES_PER_REQUEST = 300;
/** Files beyond this many requests are not analyzed; the coverage reports them. */
export const MAX_REQUESTS = 20;

type Catalog = { workspace_id: string; max_selection: number; items: { id: string }[] };
const base = (id: string) => "/api/v1/workspaces/" + encodeURIComponent(id) + "/repositories/code-graph/";

function parameters(ids: string[]) {
  const params = new URLSearchParams();
  for (const id of new Set(ids)) params.append("repository_ids", id);
  return params;
}

export async function listGraph(workspaceId: string, signal: AbortSignal): Promise<WorkspaceSummary> {
  const init: RequestInit = { signal, cache: "no-store" };
  const catalog = await readJson<Catalog>(base(workspaceId) + "repositories", init);
  if (catalog.workspace_id !== workspaceId || !(catalog.max_selection > 0)) throw new Error("Invalid workspace");
  const ids = catalog.items.map(({ id }) => id);
  const result: WorkspaceSummary = {
    workspace_id: workspaceId, max_selection: catalog.max_selection, repositories: [], status: "no_repositories", relations: {}, node_types: {},
    totals: { repositories_counted: 0, nodes: 0, edges: 0 }, limits_reached: [], warnings: [],
    coverage: { scope: "indexed_static_dependencies", repositories_requested: ids.length,
      repositories_available: 0, repositories_indexed: 0, skipped_repository_ids: [], unavailable_repository_ids: [],
      unresolved_references: 0 },
  };
  for (let i = 0; i < ids.length; i += catalog.max_selection) {
    const batch = ids.slice(i, i + catalog.max_selection);
    const part = await readJson<WorkspaceSummary>(base(workspaceId) + "summary?" + parameters(batch), init);
    if (part.workspace_id !== workspaceId || part.repositories.some(repo => !batch.includes(repo.id))) {
      throw new Error("Invalid repository scope");
    }
    if (ids.length <= catalog.max_selection) return { ...part, max_selection: catalog.max_selection };
    result.repositories.push(...part.repositories);
    result.warnings.push(...part.warnings);
    result.limits_reached.push(...part.limits_reached);
    for (const field of ["nodes", "edges", "repositories_counted"] as const) result.totals[field] += part.totals[field];
    for (const field of ["repositories_available", "repositories_indexed", "unresolved_references"] as const) {
      result.coverage[field] += part.coverage[field];
    }
    result.coverage.skipped_repository_ids.push(...part.coverage.skipped_repository_ids);
    result.coverage.unavailable_repository_ids.push(...part.coverage.unavailable_repository_ids);
    for (const key of ["relations", "node_types"] as const) {
      for (const [kind, count] of Object.entries(part[key])) {
        if (Object.hasOwn(Object.prototype, kind)) continue;
        result[key][kind] = (result[key][kind] ?? 0) + count;
      }
    }
  }
  if (ids.length) {
    result.status = "partial";
    result.limits_reached.push("repository_limit");
  }
  return result;
}

export function inspectImpact(workspaceId: string, selection: ImpactSelection, signal: AbortSignal) {
  const params = parameters(selection.repository_ids);
  params.set("repository_id", selection.repository_id);
  params.set("expected_revision", selection.revision);
  for (const key of ["query", "path", "node_id"] as const) {
    const value = selection[key];
    if (value) params.set(key, value);
  }
  return readJson<WorkspaceImpact>(base(workspaceId) + "impact?" + params, { signal, cache: "no-store" });
}

/** One request after the other. A failed or foreign answer fails the whole read, so no part passes for the whole. */
export async function loadChangeImpact(
  workspaceId: string, ids: string[], files: CodeLocation[], signal: AbortSignal,
): Promise<ChangeImpact> {
  const scope = new Set(ids);
  const wanted = [...new Map(files.map((file) => [keyOf(file), file])).values()].slice(0, FILES_PER_REQUEST * MAX_REQUESTS);
  const parts: ChangeImpact[] = [];
  for (let start = 0; start < wanted.length; start += FILES_PER_REQUEST) {
    signal.throwIfAborted();
    const batch = wanted.slice(start, start + FILES_PER_REQUEST);
    const part = await readJson<ChangeImpact>(base(workspaceId) + "change-impact", {
      method: "POST", signal, cache: "no-store", body: JSON.stringify({ repository_ids: [...scope], files: batch }),
    });
    const asked = new Set(batch.map(keyOf));
    if (part.workspace_id !== workspaceId || !["ready", "partial", "truncated"].includes(part.status)
      || part.repositories.some((repo) => !scope.has(repo.id))
      || [...part.affected_files, ...part.test_candidates].some((file) => !scope.has(file.repository))
      || part.analyzed_files.some((file) => !asked.has(keyOf(file)))
      || (part.insights ?? []).some((item) => !scope.has(item.repository)
        || Boolean(item.related_repository && !scope.has(item.related_repository)))) {
      throw new Error("Invalid change impact scope");
    }
    parts.push(readInsights(part));
  }
  return mergeImpacts(workspaceId, parts);
}

export async function loadArchitecture(workspaceId: string, ids: string[], signal: AbortSignal): Promise<SystemGraph> {
  const graph = await readJson<SystemGraph>(base(workspaceId) + "architecture?" + parameters(ids), { signal, cache: "no-store" });
  const revisions = new Map(graph.repositories.map((repo) => [repo.id, repo.revision]));
  const files = new Set(graph.files.map((file) => file.id));
  if (graph.workspace_id !== workspaceId || revisions.size !== ids.length || graph.repositories.length !== ids.length
    || ids.some((id) => !revisions.has(id)) || files.size !== graph.files.length
    || graph.files.some((file) => !file.revision || revisions.get(file.repository) !== file.revision)
    || graph.links.some((link) => !files.has(link.source) || !files.has(link.target))) {
    throw new Error("Invalid architecture scope");
  }
  return graph;
}
