import type { ImpactEdge, ImpactPath } from "./api";
import { stepLevel, type EvidenceLevel, type ImpactMap } from "./codeMapModel";

// The graph shows one page per column, so it stays readable however many dependents an item has.
export const PAGE_SIZE = 4;

const NODE_SHARE = 0.72; // Part of a column taken by its node; the rest is room for the edges.
const WIDE = { height: 68, pitch: 84 };
const COMPACT = { height: 48, pitch: 58, indent: 24, rail: 8 };

export type GraphColumn = {
  distance: number;
  shown: string[];
  total: number;
  from: number;
  previous: string | null;
  next: string | null;
};

export type GraphNode = { id: string; left: number; top: number; compactLeft: number; compactTop: number };

export type GraphEdge = {
  id: string; from: string; to: string; relation: string; level: EvidenceLevel; onChain: boolean;
  wide: string; compact: string;
};

export type ImpactGraph = {
  columns: GraphColumn[];
  nodes: GraphNode[];
  edges: GraphEdge[];
  nodeWidth: number;
  height: number;
  compactHeight: number;
};

const predecessor = (path: ImpactPath): string | undefined => path.node_ids[path.node_ids.length - 2];

function originIds(map: ImpactMap): string[] {
  const used = new Set(Object.values(map.paths).map((path) => path.node_ids[0]));
  const seeds = map.seeds.map((seed) => seed.id);
  return [...new Set([...seeds, ...used])].filter((id) => used.has(id) && map.nodes[id] && !map.paths[id]);
}

/** Puts dependents of the same item next to each other. Arrow keys must use this order in the graph. */
export function orderForGraph(map: ImpactMap): ImpactMap {
  let rank = new Map(originIds(map).map((id, index) => [id, index]));
  const lanes = map.lanes.map((lane) => {
    const previous = rank;
    const position = (path: ImpactPath) => previous.get(predecessor(path) ?? "") ?? Number.MAX_SAFE_INTEGER;
    const paths = [...lane.paths].sort((left, right) => position(left) - position(right));
    rank = new Map(paths.map((path, index) => [path.node_id, index]));
    return { ...lane, paths };
  });
  return { ...map, lanes };
}

/** What paging to an item selects. An origin is no choice itself, so its first dependent is selected. */
function pagingChoice(map: ImpactMap, id: string | undefined): string | null {
  if (!id) return null;
  if (map.paths[id]) return id;
  return map.lanes.flatMap((lane) => lane.paths).find((path) => path.node_ids[0] === id)?.node_id ?? null;
}

/** The page of `eligible` that holds the selected path, else the first dependent of the selected item. */
function pageColumn(map: ImpactMap, selected: ImpactPath, distance: number, ids: string[], eligible: string[]): GraphColumn {
  const chosen = eligible.findIndex((id) => selected.node_ids.includes(id));
  const child = eligible.findIndex((id) => map.paths[id] && predecessor(map.paths[id]) === selected.node_id);
  const start = Math.floor(Math.max(chosen >= 0 ? chosen : child, 0) / PAGE_SIZE) * PAGE_SIZE;
  const shown = eligible.slice(start, start + PAGE_SIZE);
  const from = shown.length ? ids.indexOf(shown[0]) : 0;
  const end = shown.length ? ids.indexOf(shown[shown.length - 1]) + 1 : 0;
  return {
    distance, shown, total: ids.length, from,
    previous: pagingChoice(map, ids[from - 1]), next: pagingChoice(map, ids[end]),
  };
}

/** The origins, then one column per lane with only the dependents of items that are shown before it. */
function pageColumns(map: ImpactMap, selected: ImpactPath): GraphColumn[] {
  const chain = new Set(selected.node_ids);
  const origins = originIds(map);
  const columns = [pageColumn(map, selected, 0, origins, origins)];
  const visible = new Set(columns[0].shown);
  map.lanes.forEach((lane) => {
    const eligible = lane.paths.filter((path) => {
      const before = predecessor(path);
      return chain.has(path.node_id) || !before || !map.nodes[before] || visible.has(before);
    });
    const column = pageColumn(map, selected, lane.distance, lane.paths.map((path) => path.node_id), eligible.map((path) => path.node_id));
    column.shown.forEach((id) => visible.add(id));
    columns.push(column);
  });
  return columns;
}

/** Narrow frames show the same nodes as an indented tree: the row of each node in it. */
function treeRows(map: ImpactMap, selected: ImpactPath, all: string[]): Map<string, number> {
  const visible = new Set(all);
  const parent = (id: string): string | undefined => {
    const step = selected.node_ids.indexOf(id);
    if (step >= 0) return selected.node_ids[step - 1];
    return map.paths[id] ? predecessor(map.paths[id]) : undefined;
  };
  const rows = new Map<string, number>();
  const visit = (id: string) => {
    if (rows.has(id)) return;
    rows.set(id, rows.size);
    all.filter((item) => parent(item) === id).forEach(visit);
  };
  all.filter((id) => !visible.has(parent(id) ?? "")).forEach(visit);
  all.forEach(visit);
  return rows;
}

function placeNodes(columns: GraphColumn[], rows: number, pitch: number, treeRow: Map<string, number>): Map<string, GraphNode> {
  const nodes = new Map<string, GraphNode>();
  columns.forEach((item, columnIndex) => item.shown.forEach((id, row) => nodes.set(id, {
    id,
    left: columnIndex * pitch,
    top: (row + (rows - item.shown.length) / 2) * WIDE.pitch,
    compactLeft: columnIndex * COMPACT.indent,
    compactTop: (treeRow.get(id) ?? 0) * COMPACT.pitch,
  })));
  return nodes;
}

function edgeCurves(from: GraphNode, to: GraphNode, nodeWidth: number): Pick<GraphEdge, "wide" | "compact"> {
  const x = from.left + nodeWidth;
  const y = from.top + WIDE.height / 2;
  const endY = to.top + WIDE.height / 2;
  const middle = (x + to.left) / 2;
  const rail = from.compactLeft + COMPACT.rail;
  const compactY = to.compactTop + COMPACT.height / 2;
  return {
    wide: `M ${x} ${y} C ${middle} ${y}, ${middle} ${endY}, ${to.left} ${endY}`,
    compact: `M ${rail} ${from.compactTop + COMPACT.height} V ${compactY - 12} Q ${rail} ${compactY}, ${to.compactLeft} ${compactY}`,
  };
}

/** The steps of the selected path and the last step to every other shown node. */
function drawEdges(map: ImpactMap, selected: ImpactPath, all: string[], nodes: Map<string, GraphNode>, nodeWidth: number): GraphEdge[] {
  const edges = new Map<string, GraphEdge>();
  function addStep(path: ImpactPath, index: number) {
    const id = path.edge_ids[index];
    const from = nodes.get(path.node_ids[index]);
    const to = nodes.get(path.node_ids[index + 1]);
    if (!id || !from || !to || edges.has(id)) return;
    edges.set(id, {
      id, from: from.id, to: to.id, relation: path.relations[index],
      level: stepLevel(path.relations[index], path.confidence[index]),
      onChain: selected.edge_ids.includes(id),
      ...edgeCurves(from, to, nodeWidth),
    });
  }
  selected.edge_ids.forEach((_, index) => addStep(selected, index));
  all.forEach((id) => { if (map.paths[id]) addStep(map.paths[id], map.paths[id].edge_ids.length - 1); });
  // The selected path is painted last, above the others.
  return [...edges.values()].sort((left, right) => Number(left.onChain) - Number(right.onChain));
}

/** One page per column around the selected path. `map` comes from orderForGraph; edges are recorded path steps only. */
export function buildImpactGraph(map: ImpactMap, selected: ImpactPath): ImpactGraph {
  const columns = pageColumns(map, selected);
  const all = columns.flatMap((item) => item.shown);
  const pitch = 100 / (columns.length - 1 + NODE_SHARE);
  const nodeWidth = pitch * NODE_SHARE;
  const rows = Math.max(...columns.map((item) => item.shown.length));
  const nodes = placeNodes(columns, rows, pitch, treeRows(map, selected, all));
  return {
    columns, nodeWidth, nodes: [...nodes.values()],
    height: (rows - 1) * WIDE.pitch + WIDE.height,
    edges: drawEdges(map, selected, all, nodes, nodeWidth),
    compactHeight: Math.max(all.length - 1, 0) * COMPACT.pitch + COMPACT.height,
  };
}

export function additionalLinks(map: ImpactMap, edges: ImpactEdge[]) {
  const drawn = new Set(Object.values(map.paths).flatMap((path) => path.edge_ids));
  const counts = new Map<string, number>();
  const links = edges.filter((edge) => !drawn.has(edge.id) && map.nodes[edge.source_node_id] && map.nodes[edge.target_node_id]);
  for (const edge of links) {
    for (const id of new Set([edge.source_node_id, edge.target_node_id])) counts.set(id, (counts.get(id) ?? 0) + 1);
  }
  return { links, counts };
}
