import type { PanelTaskRow } from "./taskTypes";

/** The Actions whose last run failed come first; the rest keep the server's order. */
export function failedFirst(tasks: PanelTaskRow[]): PanelTaskRow[] {
  const failed = (task: PanelTaskRow) => Number(task.last_run_status === "failed" || task.last_run_status === "error");
  return [...tasks].sort((left, right) => failed(right) - failed(left));
}
