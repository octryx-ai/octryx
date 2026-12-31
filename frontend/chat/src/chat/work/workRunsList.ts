// Work › Runs, pure: order, filters, repeats and the list's address.
import { formatExactTime, timeOf } from "../../features/format/dateTime";
import { RUN_MARK_PARAM } from "../workflowRun/runReturnAddress";
import { needsPerson, runName, runWorkflowTitle, statusWord, type WorkRunRow } from "./workRunsModel";

export type RunStatusFilter = "" | "needs" | "running" | "failed" | "ended";
export type RunFilters = { status: RunStatusFilter; workflow: string };
export const NO_RUN_FILTERS: RunFilters = { status: "", workflow: "" };

export const STATUS_FILTERS: Array<{ value: RunStatusFilter; label: string }> = [
  { value: "", label: "All statuses" },
  { value: "needs", label: "Needs you" },
  { value: "running", label: "Running" },
  { value: "failed", label: "Failed" },
  { value: "ended", label: "Done or stopped" },
];

const ENDED_WORDS = ["Shipped", "Done", "Stopped"];

export function matchesStatus(run: WorkRunRow, status: RunStatusFilter): boolean {
  if (status === "needs") return needsPerson(run);
  if (status === "running" || status === "failed") return run.status === status;
  if (status === "ended") return ENDED_WORDS.includes(statusWord(run));
  return true;
}

export function filterRuns(runs: WorkRunRow[], filters: RunFilters): WorkRunRow[] {
  return runs.filter((run) => matchesStatus(run, filters.status) && (!filters.workflow || run.workflow_key === filters.workflow));
}

/** What waits for a person first, then the newest start; an unknown start goes last. */
export function orderRuns(runs: WorkRunRow[]): WorkRunRow[] {
  const startOf = (run: WorkRunRow) => timeOf(run.created_at) ?? 0;
  return [...runs].sort((left, right) => Number(needsPerson(right)) - Number(needsPerson(left)) || startOf(right) - startOf(left));
}

export function workflowOptions(runs: WorkRunRow[]): Array<{ value: string; label: string }> {
  const titles = new Map(runs.map((run) => [run.workflow_key, runWorkflowTitle(run)]));
  return Array.from(titles).map(([value, label]) => ({ value, label })).sort((left, right) => left.label.localeCompare(right.label));
}

/** The runs that share their name and workflow with another run of the list. */
export function repeatedRunIds(runs: WorkRunRow[]): Set<string> {
  const groups = new Map<string, string[]>();
  for (const run of runs) {
    const key = JSON.stringify([run.workflow_key, runName(run)]);
    groups.set(key, [...(groups.get(key) ?? []), run.id]);
  }
  return new Set(Array.from(groups.values()).filter((ids) => ids.length > 1).flat());
}

// The run list carries no trigger, so a repeat says so instead of guessing one.
export function repeatText(run: WorkRunRow): string {
  const start = formatExactTime(run.created_at);
  return [start ? `Started ${start}` : "Start not reported", `Run ${run.id.slice(0, 8)}`, "Trigger not reported"].join(" · ");
}

export function readRunFilters(search: string): RunFilters {
  const params = new URLSearchParams(search);
  const status = params.get("runs_status") ?? "";
  return {
    status: STATUS_FILTERS.find((option) => option.value === status)?.value ?? "",
    workflow: params.get("runs_workflow") ?? "",
  };
}

export const readMarkedRun = (search: string): string => new URLSearchParams(search).get(RUN_MARK_PARAM) ?? "";

export function currentSearch(): string {
  try {
    return window.location.search;
  } catch {
    return "";
  }
}

export function writeRunsAddress(filters: RunFilters, markedRun: string) {
  try {
    const url = new URL(window.location.href);
    const values = { runs_status: filters.status, runs_workflow: filters.workflow, [RUN_MARK_PARAM]: markedRun };
    for (const [key, value] of Object.entries(values)) {
      if (value) url.searchParams.set(key, value);
      else url.searchParams.delete(key);
    }
    if (url.toString() !== window.location.href) window.history.replaceState(window.history.state, "", url.toString());
  } catch {
    // An address that cannot be written leaves the list usable.
  }
}
