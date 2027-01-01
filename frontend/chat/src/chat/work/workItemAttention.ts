import { automationReasonsText } from "./workAutomationText";
import { workItemExceptions } from "./workItemExceptions";
import type { WorkItem } from "./workItemTypes";

const needsAttention = (item: WorkItem) => workItemExceptions(item).some((entry) => entry.tone !== "running");

/** Items with an attention or problem badge first; otherwise the given order. */
export function attentionFirst(items: WorkItem[]): WorkItem[] {
  return items.filter(needsAttention).concat(items.filter((item) => !needsAttention(item)));
}

/** The recorded reasons behind "Blocked" or "review"; empty when the badge already says everything. */
export function stillReason(item: WorkItem): string {
  const exceptions = workItemExceptions(item);
  const eligibility = item.automation_eligibility;
  if (exceptions.some((entry) => entry.key === "blocked")) {
    return automationReasonsText(eligibility?.blocking_reasons).join(" · ") || "No reason recorded";
  }
  if (exceptions.some((entry) => entry.key === "review")) return automationReasonsText(eligibility?.review_reasons).join(" · ");
  return "";
}
