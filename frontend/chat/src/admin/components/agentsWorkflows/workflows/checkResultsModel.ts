// Check results, pure: the order (blocked first, then newest), the filters and the workflow a result leads to.
import { timeOf } from "../../../../features/format/dateTime";
import type { CheckOutcome, CheckResultRow, FlowWorkflowRow } from "./workflowsModel";

export type CheckFilter = { state: string; workflow: string; runtime: string };
export const NO_CHECK_FILTER: CheckFilter = { state: "", workflow: "", runtime: "" };
export const BLOCKED_STATE = "stop_blocked";

const blockedRank = (row: CheckResultRow) => (row.state === BLOCKED_STATE ? 0 : 1);

export function orderCheckResults(rows: CheckResultRow[]): CheckResultRow[] {
  return [...rows].sort((a, b) =>
    blockedRank(a) - blockedRank(b) || (timeOf(b.createdAt) ?? 0) - (timeOf(a.createdAt) ?? 0));
}

export function filterCheckResults(rows: CheckResultRow[], filter: CheckFilter): CheckResultRow[] {
  return rows.filter((row) => (!filter.state || row.state === filter.state)
    && (!filter.workflow || row.workflowKey === filter.workflow)
    && (!filter.runtime || row.runtime === filter.runtime));
}

/** The values a filter offers: what the loaded rows contain, plus the current choice. */
export function filterValues(rows: CheckResultRow[], field: "state" | "workflowKey" | "runtime", chosen: string): string[] {
  return Array.from(new Set([...rows.map((row) => row[field]), chosen])).filter(Boolean).sort();
}

const STATE_ORDER = [BLOCKED_STATE, "not_verified", "passed"];
const stateRank = (state: string) => (STATE_ORDER.includes(state) ? STATE_ORDER.indexOf(state) : STATE_ORDER.length);

/** The result states on offer, blocked first, each with its number of rows under the other filters. */
export function stateCounts(rows: CheckResultRow[], filter: CheckFilter): { state: string; count: number }[] {
  return filterValues(rows, "state", filter.state)
    .sort((a, b) => stateRank(a) - stateRank(b))
    .map((state) => ({ state, count: filterCheckResults(rows, { ...filter, state }).length }));
}

const outcomeRank = (check: CheckOutcome) => (check.outcome !== "failed" ? 2 : check.blocking ? 0 : 1);

export function orderedOutcomes(row: CheckResultRow): CheckOutcome[] {
  return [...row.results].sort((a, b) => outcomeRank(a) - outcomeRank(b));
}

/** Workflow ids by key; null marks a key that several workflows share, so a link never guesses between them. */
export function workflowIdsByKey(flows: Pick<FlowWorkflowRow, "key" | "flowId">[]): Map<string, string | null> {
  const ids = new Map<string, string | null>();
  for (const flow of flows) ids.set(flow.key, ids.has(flow.key) ? null : flow.flowId);
  return ids;
}

// A phase is checked under "workflow#phase"; its definition is the workflow.
export function linkedWorkflowId(ids: Map<string, string | null>, workflowKey: string): string | null {
  return ids.get(workflowKey) ?? ids.get(workflowKey.split("#")[0]) ?? null;
}
