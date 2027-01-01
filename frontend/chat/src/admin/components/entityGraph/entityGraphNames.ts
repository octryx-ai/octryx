// Tells configured settings with the same name apart by where they are set. The only source is the node's
// description ("PATH line NUMBER: VALUE"): a plain path and line are used, the value and any other text never are.

import type { EntityGraphNode } from "./entityGraphTypes";

export type NamedNode = Pick<EntityGraphNode, "id" | "display_name">
  & Partial<Pick<EntityGraphNode, "node_type" | "description" | "layer">>;
type Location = { segments: string[]; line: string };

// Neither spaces nor colons in the path, so a match always ends before the value starts.
const LOCATION = /^([\p{L}\p{N}._@+~/-]{1,512}) line ([1-9]\d{0,6}): /u;
const SEGMENT_CHARS = 24;

function sourceLocation(node: NamedNode): Location | null {
  if (node.node_type !== "ConfiguredSetting" || (node.layer && node.layer !== "configuration")) return null;
  const found = typeof node.description === "string" ? LOCATION.exec(node.description) : null;
  if (!found) return null;
  const segments = found[1].replace(/^\//, "").split("/");
  return segments.some((segment) => !segment || segment === "." || segment === "..") ? null : { segments, line: found[2] };
}

// The end of a long segment stays: it holds the file extension.
function shortSegment(segment: string): string {
  return segment.length > SEGMENT_CHARS ? `…${segment.slice(1 - SEGMENT_CHARS)}` : segment;
}

// The file and line, led by the folder `depth` levels up when there is one.
function locationHint({ segments, line }: Location, depth: number): string {
  const file = `${shortSegment(segments[segments.length - 1])}:${line}`;
  const up = Math.min(depth, segments.length - 1);
  if (!up) return file;
  return `${shortSegment(segments[segments.length - 1 - up])}/${up > 1 ? "…/" : ""}${file}`;
}

// The shallowest depth that tells all locations apart, else the one that tells most of them apart.
function hintDepth(locations: Location[]): number {
  const deepest = Math.max(...locations.map((location) => location.segments.length)) - 1;
  let best = { depth: 0, distinct: 0 };
  for (let depth = 0; depth <= deepest; depth += 1) {
    const distinct = new Set(locations.map((location) => locationHint(location, depth))).size;
    if (distinct > best.distinct) best = { depth, distinct };
    if (distinct === locations.length) break;
  }
  return best.depth;
}

/** A short "file:line" by node id, only for settings whose name repeats at different known locations. */
export function sourceHints(nodes: NamedNode[]): Map<string, string> {
  const groups = new Map<string, Map<string, Location>>();
  for (const node of nodes) {
    const location = sourceLocation(node);
    if (!location) continue;
    const group = groups.get(node.display_name) ?? new Map<string, Location>();
    groups.set(node.display_name, group.set(node.id, location));
  }
  const hints = new Map<string, string>();
  for (const group of groups.values()) {
    const distinct = new Map([...group.values()].map((location) => [`${location.segments.join("/")}:${location.line}`, location]));
    if (distinct.size < 2) continue;
    const depth = hintDepth([...distinct.values()]);
    for (const [id, location] of group) hints.set(id, locationHint(location, depth));
  }
  return hints;
}

export function entityTitle(name: string, hint?: string): string {
  return hint ? `${name} · ${hint}` : name;
}
