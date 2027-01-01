// The Work filters of each Workspace, kept for this browser tab: opening a run or a full-page item is a page load, and
// the way back must show the same list. Not in the address, where the search text would end up in shared links.
import { useState } from "react";

import type { WorkFilters } from "./workTypes";
import { EMPTY_WORK_FILTERS } from "./workUtils";

const storageKey = (workspaceId: string) => `octryx.work.filters.${workspaceId}`;

function tabStorage(): Storage | null {
  try {
    return typeof window === "undefined" ? null : window.sessionStorage ?? null;
  } catch {
    return null; // storage switched off in the browser
  }
}

function validFilters(raw: unknown): WorkFilters {
  if (!raw || typeof raw !== "object") return EMPTY_WORK_FILTERS;
  const saved = raw as Record<string, unknown>;
  const entries = Object.entries(EMPTY_WORK_FILTERS).map(([key, empty]) => {
    const value = saved[key];
    const valid = Array.isArray(empty)
      ? Array.isArray(value) && value.every((entry) => typeof entry === "string")
      : typeof value === "string";
    return [key, valid ? value : empty];
  });
  return Object.fromEntries(entries) as WorkFilters;
}

export function readWorkFilters(workspaceId: string): WorkFilters {
  if (!workspaceId) return EMPTY_WORK_FILTERS;
  try {
    const saved = tabStorage()?.getItem(storageKey(workspaceId));
    return saved ? validFilters(JSON.parse(saved)) : EMPTY_WORK_FILTERS;
  } catch {
    return EMPTY_WORK_FILTERS;
  }
}

export function storeWorkFilters(workspaceId: string, filters: WorkFilters): void {
  if (!workspaceId) return;
  const empty = Object.values(filters).every((value) => value.length === 0);
  try {
    if (empty) tabStorage()?.removeItem(storageKey(workspaceId));
    else tabStorage()?.setItem(storageKey(workspaceId), JSON.stringify(filters));
  } catch {
    // A full or blocked storage only loses the memory, never the filter on screen.
  }
}

export function useWorkFilters(workspaceId: string): [WorkFilters, (filters: WorkFilters) => void] {
  const [saved, setSaved] = useState(() => ({ workspaceId, filters: readWorkFilters(workspaceId) }));
  const current = saved.workspaceId === workspaceId ? saved : { workspaceId, filters: readWorkFilters(workspaceId) };
  if (current !== saved) setSaved(current);
  const setFilters = (filters: WorkFilters) => {
    storeWorkFilters(workspaceId, filters);
    setSaved({ workspaceId, filters });
  };
  return [current.filters, setFilters];
}
