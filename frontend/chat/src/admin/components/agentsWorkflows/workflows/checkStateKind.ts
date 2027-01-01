import type { BadgeKind } from "../badgeLabels";

export function checkStateKind(state: string): BadgeKind {
  if (state === "passed") return "active";
  return state === "stop_blocked" ? "danger" : "attention";
}
