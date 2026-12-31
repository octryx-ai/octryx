// What a tab page showed before a detail opened above it: the page unmounts meanwhile and starts from this on return.
// It lasts while the app stays open and is cleared with the person's data.

import type { ChatFilter } from "./chatStatus";
import type { RunFilter } from "./mobileRuns";

export type TaskView = { workspace: string; mine: boolean; state: string; query: string };

const runFilters = new Map<string, RunFilter>();
let chatSearch = "";
let chatFilter: ChatFilter = "all";
let taskView: TaskView | null = null;

export const keptRunFilter = (workspace: string): RunFilter | null => runFilters.get(workspace) ?? null;

export function keepRunFilter(workspace: string, filter: RunFilter): void {
  runFilters.set(workspace, filter);
}

export const keptChatSearch = () => chatSearch;

export function keepChatSearch(query: string): void {
  chatSearch = query;
}

export const keptChatFilter = () => chatFilter;

export function keepChatFilter(filter: ChatFilter): void {
  chatFilter = filter;
}

/** Another Workspace has other states, so only the state filter does not carry over. */
export function keptTaskView(workspace: string): TaskView | null {
  if (!taskView) return null;
  return taskView.workspace === workspace ? taskView : { ...taskView, workspace, state: "" };
}

export function keepTaskView(view: TaskView): void {
  taskView = view;
}

export function forgetTaskView(): void {
  taskView = null;
}

export function clearPageViews(): void {
  runFilters.clear();
  chatSearch = "";
  chatFilter = "all";
  taskView = null;
}
