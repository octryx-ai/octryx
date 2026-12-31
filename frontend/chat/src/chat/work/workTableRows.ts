import type { WorkItem } from "./workItemTypes";
import { workStateKey } from "./workBoardColumns";

export const WORK_TABLE_PAGE_SIZE = 50;

/** When the item last changed (at the source, else here), as a sortable number; 0 when unknown. */
function workItemUpdatedAt(item: WorkItem): number {
  const value = Date.parse(item.last_source_updated_at || item.updated_at || "");
  return Number.isFinite(value) ? value : 0;
}

/** The table's rows: newest first; Done items left out unless asked for. */
export function workTableRows(items: WorkItem[], showDone: boolean): { rows: WorkItem[]; doneHidden: number } {
  const done = (item: WorkItem) => workStateKey(item.work_state) === "done";
  const kept = showDone ? items : items.filter((item) => !done(item));
  const rows = [...kept].sort((left, right) => workItemUpdatedAt(right) - workItemUpdatedAt(left));
  return { rows, doneHidden: items.length - kept.length };
}
