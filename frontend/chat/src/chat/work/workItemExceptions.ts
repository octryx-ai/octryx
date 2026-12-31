import { isNativeSource, sourceBeforeNoun, sourceLabel } from "./incident/workSourceModel";
import type { WorkItem } from "./workItemTypes";

export type WorkException = { key: string; label: string; tone: "attention" | "danger" | "running" };

const SYNC_PROBLEMS: Record<string, string> = {
  conflict: "Sync conflict",
  "sync-error": "Sync failed",
  failed: "Sync failed",
};

const removedText = (item: WorkItem) => `Removed from the ${sourceBeforeNoun(item.source_type)} filter`;

// A Done item never reads "Blocked", even while the automation eligibility still lists reasons.
const CLOSED_STATES = new Set(["done", "closed", "cancelled", "canceled"]);

export function workItemExceptions(item: WorkItem): WorkException[] {
  const exceptions: WorkException[] = [];
  const eligibility = item.automation_eligibility;
  const state = String(item.work_state || "").trim().toLowerCase();
  const open = !CLOSED_STATES.has(state);
  const blocked = open
    && (state === "blocked" || eligibility?.mode === "blocked" || (eligibility?.blocking_reasons.length ?? 0) > 0);
  if (blocked) exceptions.push({ key: "blocked", label: "Blocked", tone: "attention" });
  if (state === "rejected") exceptions.push({ key: "rejected", label: "Rejected", tone: "danger" });
  if (open && !blocked && eligibility?.requested && eligibility.can_start) {
    exceptions.push(eligibility.mode === "needs_review"
      ? { key: "review", label: "Agent may start · review", tone: "attention" }
      : { key: "agent", label: "Agent may start", tone: "running" });
  }
  const syncState = String(item.sync_state || "").trim().toLowerCase();
  const sync = syncState === "removed_from_source_filter" ? removedText(item) : SYNC_PROBLEMS[syncState];
  if (sync) exceptions.push({ key: "sync", label: sync, tone: "attention" });
  if (item.status_mapping?.source === "unmapped") exceptions.push({ key: "unmapped", label: "Status not mapped", tone: "attention" });
  return exceptions;
}

export function firstException(item: WorkItem): WorkException | null {
  return workItemExceptions(item)[0] ?? null;
}

const words = (value: string | null | undefined) => String(value || "").trim().replaceAll("_", " ");

export function workItemDetailStatus(item: WorkItem): string {
  const source = sourceBeforeNoun(item.source_type);
  const status = words(item.source_status);
  return [
    status ? `${sourceLabel(item.source_type)}: ${status}` : isNativeSource(item.source_type) ? "" : `No ${source} status`,
    words(item.work_state),
    item.priority ? `Priority ${words(item.priority)}` : "",
  ].filter(Boolean).join(" · ");
}
