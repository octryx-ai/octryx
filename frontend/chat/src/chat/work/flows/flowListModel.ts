// The order and the filter of a Workspace's flows, pure: the next run first, flows without a next run after it,
// paused flows last.
import { timeOf } from "../../../features/format/dateTime";
import type { Flow } from "./workFlowsModel";

export type FlowFilter = "all" | "active" | "paused";
type Listed = Pick<Flow, "active" | "nextRunAt">;

function nextRun(flow: Listed): number {
  if (!flow.active) return Number.MAX_SAFE_INTEGER;
  return timeOf(flow.nextRunAt) ?? Number.MAX_SAFE_INTEGER - 1;
}

export function orderFlows<Item extends Listed>(flows: Item[]): Item[] {
  return [...flows].sort((a, b) => nextRun(a) - nextRun(b));
}

export function filterFlows<Item extends Listed>(flows: Item[], filter: FlowFilter): Item[] {
  return filter === "all" ? flows : flows.filter((flow) => flow.active === (filter === "active"));
}
