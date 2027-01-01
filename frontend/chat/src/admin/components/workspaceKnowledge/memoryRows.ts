import { apiTimeOf } from "../../../features/workspaceKnowledge/apiTime";
import type { MemoryItem } from "./memoryApi";
import { PAST_STATES } from "./memoryHistoryModel";

export type MemoryPlaces = ReadonlyMap<string, number>;

export function placeOf(item: MemoryItem, places: MemoryPlaces): number {
  return places.get(item.id) ?? apiTimeOf(item.created_at) ?? 0;
}

// A correction creates a new item; it takes over the place of the item it replaced.
export function correctionPlaces(items: MemoryItem[], corrected: MemoryPlaces): Map<string, number> {
  const places = new Map<string, number>();
  for (const item of items) {
    const place = item.supersedes_id ? corrected.get(item.supersedes_id) : undefined;
    if (place !== undefined) places.set(item.id, place);
  }
  return places;
}

// How many loaded versions an item replaced; orders versions that share one place.
function depthOf(item: MemoryItem, byId: Map<string, MemoryItem>): number {
  const seen = new Set<string>([item.id]);
  let depth = 0;
  let previous = item.supersedes_id;
  while (previous && byId.has(previous) && !seen.has(previous)) {
    seen.add(previous);
    depth += 1;
    previous = byId.get(previous)?.supersedes_id ?? null;
  }
  return depth;
}

export function memoryRows(items: MemoryItem[], history: boolean, places: MemoryPlaces): MemoryItem[] {
  const byId = new Map(items.map((item) => [item.id, item]));
  return items.filter((item) => history || !PAST_STATES.includes(item.state))
    .sort((a, b) => placeOf(b, places) - placeOf(a, places) || depthOf(b, byId) - depthOf(a, byId));
}
