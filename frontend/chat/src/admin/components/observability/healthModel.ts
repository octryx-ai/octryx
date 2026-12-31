// Observability → Health: one row per thing that can break; unknown and disabled are their own states.
import type { AdminTab } from "../../../features/governance/adminPanelTypes.governance";
import type { BadgeTone } from "./obUi";

export type HealthStatus = "ok" | "degraded" | "failing" | "unknown" | "disabled";
export type HealthLink = { tab?: AdminTab; href?: string; label: string } | null;
export type HealthRow = {
  component: string;
  status: HealthStatus;
  since: string | null;
  last_check: string | null;
  detail: string;
  link: HealthLink;
};
export type HealthGroup = { key: string; label: string; owner: string; rows: HealthRow[] };
export type HealthPayload = { checked_at: string; summary: Record<HealthStatus, number>; groups: HealthGroup[] };

export const HEALTH_BADGES: Record<HealthStatus, [BadgeTone, string]> = {
  ok: ["active", "✓ OK"],
  failing: ["danger", "✕ failing"],
  degraded: ["attention", "! degraded"],
  unknown: ["neutral", "? unknown"],
  disabled: ["neutral", "– disabled"],
};

export const HEALTH_ORDER: HealthStatus[] = ["failing", "degraded", "unknown", "ok", "disabled"];
export const HEALTH_VIEW = { status: "" };

export type HealthListRow = HealthRow & { key: string; group: string };

/** Every component in one list: the worst status first whatever its group, then the longest standing. */
export function healthList(groups: HealthGroup[]): HealthListRow[] {
  const since = (row: HealthRow) => (row.since ? Date.parse(row.since) || Infinity : Infinity);
  return groups
    .flatMap((group) => group.rows.map((row) => ({ ...row, key: `${group.key}/${row.component}`, group: group.label })))
    .sort((a, b) => HEALTH_ORDER.indexOf(a.status) - HEALTH_ORDER.indexOf(b.status)
      || (since(a) === since(b) ? 0 : since(a) - since(b)));
}

/** The worst status of a group, for the Overview strip: failing > degraded > unknown > ok > disabled. */
export function worstStatus(rows: HealthRow[]): HealthStatus {
  for (const status of ["failing", "degraded", "unknown", "ok"] as HealthStatus[]) {
    if (rows.some((row) => row.status === status)) return status;
  }
  return rows.length ? "disabled" : "unknown";
}

export function countByStatus(rows: HealthRow[]): Partial<Record<HealthStatus, number>> {
  const counts: Partial<Record<HealthStatus, number>> = {};
  for (const row of rows) counts[row.status] = (counts[row.status] ?? 0) + 1;
  return counts;
}
