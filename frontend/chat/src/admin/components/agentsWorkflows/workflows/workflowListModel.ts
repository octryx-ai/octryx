// The Workflows list, pure: the rows, the filters and the page's address (the list or one open workflow).
import { formatExactTime, formatRelative, timeOf } from "../../../../features/format/dateTime";
import { formatLocaleDateTime, localTimeZone, type Locale } from "../../../../i18n/index";
import { PHASED_PARAM } from "../../../editorLinks";
import { isDraft, statusLabel, type FlowWorkflowRow, type ScopeFilter, type WorkflowsOverview } from "./workflowsModel";
import { classText, workflowWords } from "./workflowsText";

export type ListedWorkflow = { id: string; key: string; title: string; row: FlowWorkflowRow };

export function listedWorkflows(overview: WorkflowsOverview): ListedWorkflow[] {
  return overview.flows.map((row): ListedWorkflow => ({ id: row.flowId, key: row.key, title: row.title, row }));
}

export type ActivityFilter = "all" | "on" | "off" | "draft";
export const ACTIVITY_FILTERS: ActivityFilter[] = ["all", "on", "off", "draft"];

export type ListFilter = {
  query: string;
  capability: string;
  scope: ScopeFilter;
  // Smoke / test / validation flows stay hidden unless asked for.
  showTestFlows?: boolean;
  activity?: ActivityFilter;
  // Rows just switched stay in the On or Off view, so the switch in use never disappears.
  keptIds?: readonly string[];
};

function matchesActivity({ id, row }: ListedWorkflow, { activity = "all", keptIds = [] }: ListFilter): boolean {
  if (activity === "all" || keptIds.includes(id)) return true;
  return activity === "draft" ? isDraft(row) : row.isActive === (activity === "on");
}

export function filterListed(items: ListedWorkflow[], filter: ListFilter): ListedWorkflow[] {
  const needle = filter.query.trim().toLowerCase();
  return items.filter((item) => {
    const row = item.row;
    if (row.testFlow && !filter.showTestFlows) return false;
    if (filter.capability && row.capabilityClass !== filter.capability) return false;
    if (filter.scope === "global" && row.projectId) return false;
    if (filter.scope === "workspace" && !row.projectId) return false;
    if (!matchesActivity(item, filter)) return false;
    return !needle || [row.key, row.title, row.description].some((value) => value.toLowerCase().includes(needle));
  });
}

/** How many workflows each quick view holds under the other filters. */
export function activityCount(items: ListedWorkflow[], filter: ListFilter, activity: ActivityFilter): number {
  return filterListed(items, { ...filter, activity, keptIds: [] }).length;
}

/** Workflows that are on first. Applied once per load, so switching one on or off never moves its row away. */
export function activeFirst(overview: WorkflowsOverview): WorkflowsOverview {
  const { flows } = overview;
  return { ...overview, flows: [...flows.filter((row) => row.isActive), ...flows.filter((row) => !row.isActive)] };
}

export function activeFilterLabels(filter: ListFilter, locale: Locale = "en"): string[] {
  const words = workflowWords(locale);
  const query = filter.query.trim();
  return [
    query ? words.searchFilter(query) : "",
    filter.activity && filter.activity !== "all" ? words.activity[filter.activity] : "",
    filter.capability ? classText(locale, filter.capability) : "",
    filter.scope === "global" ? words.scopeGlobal : filter.scope === "workspace" ? words.scopeWorkspace : "",
    filter.showTestFlows ? words.testFlowsShown : "",
  ].filter(Boolean);
}

export const listedStatusLabel = (item: ListedWorkflow, locale: Locale = "en"): string => statusLabel(item.row, locale);

const MINUTE = 60 * 1000;
const HOUR = 60 * MINUTE;
const DAY = 24 * HOUR;

function germanAge(span: number): string {
  if (span < MINUTE) return "gerade eben";
  if (span < HOUR) return `vor ${Math.floor(span / MINUTE)} Min.`;
  if (span < DAY) return `vor ${Math.floor(span / HOUR)} Std.`;
  const days = Math.floor(span / DAY);
  if (days < 60) return days === 1 ? "vor 1 Tag" : `vor ${days} Tagen`;
  return days < 730 ? `vor ${Math.floor(days / 30)} Monaten` : `vor ${Math.floor(days / 365)} Jahren`;
}

// How long ago, always in one form: "3 h ago", "25 d ago", "4 mo ago", "2 y ago"; the exact date is the tooltip.
export function ageLabel(value: string | null | undefined, now: number = Date.now(), locale: Locale = "en"): string {
  const time = timeOf(value ?? null);
  if (time === null) return "—";
  if (locale === "de") return germanAge(Math.max(0, now - time));
  const days = Math.floor((now - time) / DAY);
  if (days < 7) return formatRelative(time, "—", now);
  if (days < 60) return `${days} d ago`;
  if (days < 730) return `${Math.floor(days / 30)} mo ago`;
  return `${Math.floor(days / 365)} y ago`;
}

// The "Last changed" cell ("3 h ago", "25 d ago") with the exact moment as its tooltip; "—" when unknown.
export function lastChangedLabel(
  item: ListedWorkflow, now: number = Date.now(), locale: Locale = "en",
): { text: string; title: string } {
  const { updatedAt } = item.row;
  const title = locale === "de" ? formatLocaleDateTime(locale, updatedAt, localTimeZone(), "") : formatExactTime(updatedAt);
  return { text: ageLabel(updatedAt, now, locale), title };
}

export const VIEW_PARAM = "view";
export type WorkflowsListView = "table" | "canvas";
export type OpenWorkflow = string | null;

// `view=canvas` alone lands on the list: only an address that names a workflow opens the canvas.
export function readListView(search: string): WorkflowsListView {
  return readOpenWorkflow(search) ? "canvas" : "table";
}

export function readOpenWorkflow(search: string): OpenWorkflow {
  return (new URLSearchParams(search).get(PHASED_PARAM) ?? "").trim() || null;
}

// The address for a view and open workflow; other parameters (area, tab, workspace) stay.
export function listUrl(href: string, view: WorkflowsListView, open: OpenWorkflow): string {
  const url = new URL(href);
  url.searchParams.set(VIEW_PARAM, view);
  if (open) url.searchParams.set(PHASED_PARAM, open);
  else url.searchParams.delete(PHASED_PARAM);
  return `${url.pathname}${url.search}${url.hash}`;
}

// Leaving a workflow with unsaved edits (another workflow, a new workflow, "← All workflows") waits for the page's
// ConfirmDialog: a clean editor leaves at once, a dirty one returns the action to run once confirmed.
export function requestLeave(dirty: boolean, action: () => void): (() => void) | null {
  if (!dirty) {
    action();
    return null;
  }
  return action;
}
