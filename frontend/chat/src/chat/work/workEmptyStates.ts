import { text, type Locale } from "../../i18n/index";
import type { WorkItemsScope } from "./myWork/myWorkModel";
import type { WorkItem } from "./workItemTypes";
import type { WorkFilters } from "./workTypes";
import { hasActiveFilters } from "./workUtils";

export type WorkEmptyAction = "openConnectors" | "openSyncSettings" | "showAllItems" | "resetFilters";
export type WorkEmptyContent = {
  eyebrow: string;
  title: string;
  body: string;
  actions: Array<{ label: string; action: WorkEmptyAction }>;
};

/** Lead to pages only a Work manager may open. */
export const WORK_MANAGER_ACTIONS: WorkEmptyAction[] = ["openConnectors", "openSyncSettings"];

/** Why a list shows nothing: the Workspace has no items, a filter hides them, or none is assigned to the person. */
export type WorkListGap = "empty" | "filtered" | "unassigned";

export function workListGap(items: Pick<WorkItem, "id">[], filters: WorkFilters, scope: WorkItemsScope): WorkListGap {
  if (!items.length) return "empty";
  return scope === "mine" && !hasActiveFilters(filters) ? "unassigned" : "filtered";
}

export function workEmptyStateFor(hasIntakes: boolean, gap: WorkListGap, locale: Locale = "en"): WorkEmptyContent {
  const say = (english: string, german: string) => text(locale, english, german);
  const openIntake = { label: say("Open Intake", "Eingang öffnen"), action: "openSyncSettings" as const };
  if (gap === "unassigned") {
    return {
      eyebrow: say("My work", "Meine Arbeit"),
      title: say("No work items are assigned to you.", "Ihnen sind keine Vorgänge zugewiesen."),
      body: say("The Workspace has other work items. Show all items to see them.",
        "Der Workspace enthält andere Vorgänge. Zeigen Sie alle an, um sie zu sehen."),
      actions: [{ label: say("Show all items", "Alle Vorgänge anzeigen"), action: "showAllItems" }],
    };
  }
  if (gap === "filtered") {
    return {
      eyebrow: say("No matching work", "Keine passenden Vorgänge"),
      title: say("No work items match the current filters.", "Keine Vorgänge entsprechen den aktuellen Filtern."),
      body: say("Reset the filters to see the other work items again.",
        "Setzen Sie die Filter zurück, um die anderen Vorgänge wieder zu sehen."),
      actions: [{ label: say("Reset filters", "Filter zurücksetzen"), action: "resetFilters" }, openIntake],
    };
  }
  if (!hasIntakes) {
    return {
      eyebrow: say("Get started", "Erste Schritte"),
      title: say("No work items yet", "Noch keine Vorgänge"),
      body: say("Tasks and epics created in this Workspace appear here. Connecting an external system is optional: "
        + "an intake can import its items too.",
      "Aufgaben und Epics aus diesem Workspace erscheinen hier. Ein externes System anzubinden ist optional: "
        + "Ein Eingang kann auch dessen Vorgänge importieren."),
      actions: [openIntake, { label: say("Open connectors", "Verbindungen öffnen"), action: "openConnectors" }],
    };
  }
  return {
    eyebrow: say("Work items", "Vorgänge"),
    title: say("The intake has not imported any work items yet.", "Der Eingang hat noch keine Vorgänge importiert."),
    body: say("Run a preview in Intake to see which items match, then enable the intake.",
      "Starten Sie im Eingang eine Vorschau, um passende Vorgänge zu sehen, und aktivieren Sie ihn dann."),
    actions: [openIntake],
  };
}
