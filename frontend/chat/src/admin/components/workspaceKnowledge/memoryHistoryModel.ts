import { apiTimeOf } from "../../../features/workspaceKnowledge/apiTime";
import type { MemoryItem } from "./memoryApi";

export type MemoryView = { state: string; history: boolean; item: string };

export const MEMORY_STATES: MemoryItem["state"][] = [
  "confirmed", "observed", "contradicted", "promoted", "superseded", "expired", "forgotten",
];

// States the list only carries together with the history.
export const PAST_STATES: string[] = ["superseded", "expired", "forgotten"];

export function readMemoryView(search: string): MemoryView {
  const params = new URLSearchParams(search);
  const state = params.get("memory_state") ?? "";
  return {
    state: MEMORY_STATES.some((value) => value === state) ? state : "",
    history: params.get("memory_history") === "1",
    item: params.get("memory_item") ?? "",
  };
}

export function withMemoryView(href: string, view: MemoryView): string {
  const url = new URL(href);
  const values = { memory_state: view.state, memory_history: view.history ? "1" : "", memory_item: view.item };
  for (const [key, value] of Object.entries(values)) {
    if (value) url.searchParams.set(key, value);
    else url.searchParams.delete(key);
  }
  return url.toString();
}

export function visibleMemories(items: MemoryItem[], state: string): MemoryItem[] {
  const time = (item: MemoryItem) => apiTimeOf(item.created_at) ?? 0;
  return items.filter((item) => !state || item.state === state).sort((a, b) => time(b) - time(a));
}

export type MemoryLineage = { predecessor: MemoryItem | null; successor: MemoryItem | null; predecessorHidden: boolean };

export function lineageOf(item: MemoryItem, items: MemoryItem[]): MemoryLineage {
  const predecessor = item.supersedes_id ? items.find((entry) => entry.id === item.supersedes_id) ?? null : null;
  return {
    predecessor,
    successor: items.find((entry) => entry.supersedes_id === item.id) ?? null,
    predecessorHidden: Boolean(item.supersedes_id) && !predecessor,
  };
}
