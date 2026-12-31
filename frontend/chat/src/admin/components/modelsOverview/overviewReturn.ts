import type { AdminTab } from "../../../features/governance/adminPanelTypes.governance";

export type OverviewFilters = { provider: string; problemsOnly: boolean };
export type OverviewOrigin = { tab: AdminTab; filters: OverviewFilters; rowKey: string };

export const NO_OVERVIEW_FILTERS: OverviewFilters = { provider: "", problemsOnly: false };

// Plain module state like adminPageSection: where the overview was left, until it is opened again.
let origin: OverviewOrigin | null = null;

export function leaveOverview(next: OverviewOrigin): void {
  origin = next;
}

export const cameFromOverview = (tab: AdminTab): boolean => origin?.tab === tab;

export const overviewOrigin = (): OverviewOrigin | null => origin;

export function clearOverviewOrigin(): void {
  origin = null;
}
