import type { GraphRepository, ImpactEdge, ImpactNode, ImpactPath, ImpactTest, WorkspaceImpact, WorkspaceSummary } from "./api";

// The impact route refuses a larger selection; 25 is the documented limit when the summary does not name one.
export const selectionLimit = (summary: WorkspaceSummary) => summary.max_selection ?? 25;

export type EvidenceLevel = "verified" | "partial" | "unknown" | "structure";

export type ImpactLane = { distance: number; paths: ImpactPath[] };

export type ImpactMap = {
  nodes: Record<string, ImpactNode>;
  paths: Record<string, ImpactPath>;
  seeds: ImpactNode[];
  lanes: ImpactLane[];
};

export type ChainStep = {
  edgeId: string;
  relation: string;
  level: EvidenceLevel;
  contract: boolean;
  dependent: ImpactNode;
  target: ImpactNode;
  // The reference stands in the dependent's file, except for a contract, which names its own file.
  evidencePath: string;
  evidenceLine: number | null;
};

const isStructure = (relation: string) => relation === "defines" || relation === "contains";

export function stepLevel(relation: string, confidence: string | null | undefined): EvidenceLevel {
  if (isStructure(relation)) return "structure";
  if (confidence === "EXTRACTED") return "verified";
  return confidence === "INFERRED" || confidence === "declared" ? "partial" : "unknown";
}

// The service decides what counts as verified; the steps only say whether the rest is inferred or unknown.
export function pathLevel(path: ImpactPath): EvidenceLevel {
  if (path.evidence === "static") return "verified";
  if (path.evidence === "structure") return "structure";
  const levels = path.relations.map((relation, index) => stepLevel(relation, path.confidence[index]));
  return path.evidence === "candidate" && !levels.includes("unknown") ? "partial" : "unknown";
}

export function buildImpactMap(impact: WorkspaceImpact): ImpactMap {
  const nodes: ImpactMap["nodes"] = {};
  const paths: ImpactMap["paths"] = {};
  const lanes: ImpactLane[] = [];
  impact.nodes.forEach((node) => { nodes[node.id] = node; });
  impact.paths.forEach((path) => {
    if (!nodes[path.node_id]) return;
    paths[path.node_id] = path;
    const lane = lanes.find((item) => item.distance === path.distance);
    if (lane) lane.paths.push(path);
    else lanes.push({ distance: path.distance, paths: [path] });
  });
  lanes.sort((left, right) => left.distance - right.distance);
  return { nodes, paths, lanes, seeds: impact.seed_ids.map((id) => nodes[id]).filter(Boolean) };
}

export function chainSteps(map: ImpactMap, edges: ImpactEdge[], path: ImpactPath): ChainStep[] {
  return path.edge_ids.flatMap((edgeId, index) => {
    const target = map.nodes[path.node_ids[index]];
    const dependent = map.nodes[path.node_ids[index + 1]];
    if (!target || !dependent) return [];
    const contractPath = edges.find((edge) => edge.id === edgeId)?.path;
    return [{
      edgeId, target, dependent,
      relation: path.relations[index],
      level: stepLevel(path.relations[index], path.confidence[index]),
      contract: path.confidence[index] === "declared",
      evidencePath: contractPath ?? dependent.path,
      evidenceLine: path.reference_lines[index] ?? null,
    }];
  });
}

export function firstAffected(map: ImpactMap): string | null {
  const ordered = map.lanes.flatMap((lane) => lane.paths);
  return (ordered.find((path) => path.evidence !== "structure") ?? ordered[0])?.node_id ?? null;
}

/** The node an arrow key moves to: up and down inside a column, left towards the start, right to the next dependent. */
export function nextMapNode(map: ImpactMap, current: string, key: string): string | null {
  const path = map.paths[current];
  const lane = map.lanes.find((item) => item.distance === path?.distance);
  if (!path || !lane) return null;
  const index = lane.paths.indexOf(path);
  if (key === "ArrowUp") return lane.paths[index - 1]?.node_id ?? null;
  if (key === "ArrowDown") return lane.paths[index + 1]?.node_id ?? null;
  if (key === "Home") return lane.paths[0].node_id;
  if (key === "End") return lane.paths[lane.paths.length - 1].node_id;
  if (key === "ArrowLeft") {
    const previous = path.node_ids[path.node_ids.length - 2];
    return map.paths[previous] ? previous : null;
  }
  if (key === "ArrowRight") {
    const next = map.lanes.flatMap((item) => item.paths)
      .find((item) => item.node_ids[item.node_ids.length - 2] === current);
    return next?.node_id ?? null;
  }
  return null;
}

export type AffectedRepository = { id: string; files: { path: string; revision: string }[] };

export function affectedByRepository(impact: WorkspaceImpact): AffectedRepository[] {
  const groups: AffectedRepository[] = [];
  impact.affected_files.forEach(({ repository, path, revision }) => {
    const group = groups.find((item) => item.id === repository);
    if (group) group.files.push({ path, revision });
    else groups.push({ id: repository, files: [{ path, revision }] });
  });
  // The repository of the change comes first, the others keep the service's order.
  return groups.sort((left, right) => Number(right.id === impact.repository_id) - Number(left.id === impact.repository_id));
}

export function testsOfNode(tests: ImpactTest[], nodeId: string): ImpactTest[] {
  return tests.filter((test) => (test.source_node_id ?? test.node_id) === nodeId);
}

export const canStartFrom = (repository: GraphRepository) => Boolean(repository.run_id && repository.revision);

/** Keeps the chosen start repository while it stays in the scope, otherwise the first indexed one in the scope. */
export function originInScope(repositories: GraphRepository[], selected: string[], current: string): string {
  const usable = repositories.filter((item) => selected.includes(item.id) && canStartFrom(item));
  return (usable.find((item) => item.id === current) ?? usable[0])?.id ?? "";
}

export const nodeLabel = (node: { name: string | null; path: string }) => node.name || node.path;

export const placeLabel = (path: string, line: number | null) => (line ? `${path}:${line}` : path);

// Only abbreviate standard commit IDs and index UUIDs. The full revision remains in the scope and request.
export function shortRevision(revision: string): string {
  if (/^run:[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}$/i.test(revision)) return revision.slice(0, 12) + "…";
  return /^[0-9a-f]{40,64}$/i.test(revision) ? revision.slice(0, 12) : revision;
}
