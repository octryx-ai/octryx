import { text, type Locale } from "../../i18n/index";
import { sourceText, workStateText } from "./workBadgeText";
import { workStateKey, workStateLabel } from "./workBoardColumns";
import type { WorkFilters } from "./workTypes";
import { WORK_AUTOMATION_FILTERS } from "./workUtils";
import type { WorkWorkflowDefinition } from "../../features/work/workSyncWorkflowTypes";

export type WorkFilterKey = Exclude<keyof WorkFilters, "search">;
export type WorkFilterChip = { id: string; label: string; without: WorkFilters };
export type WorkFilterWords = { assigneeLabels: Record<string, string>; workflows: WorkWorkflowDefinition[] };

const NAMES: Record<WorkFilterKey, [string, string]> = {
  sourceStatuses: ["Source status", "Quellstatus"],
  assignees: ["Assignee", "Zugewiesen an"],
  sourceType: ["Source", "Quelle"],
  sourceProject: ["Source project", "Quellprojekt"],
  workState: ["Work state", "Arbeitsstatus"],
  syncState: ["Sync", "Synchronisierung"],
  automationMode: ["Automation", "Automatisierung"],
  labels: ["Labels", "Labels"],
  fixVersions: ["Fix version", "Lösungsversion"],
  sprints: ["Sprint", "Sprint"],
};

const SYNC: Record<string, [string, string]> = {
  imported: ["Imported", "Importiert"],
  updated: ["Updated", "Aktualisiert"],
  unchanged: ["Unchanged", "Unverändert"],
  conflict: ["Conflict", "Konflikt"],
  failed: ["Failed", "Fehlgeschlagen"],
  "sync-error": ["Failed", "Fehlgeschlagen"],
  removed_from_source_filter: ["Removed from the source filter", "Aus dem Quellfilter entfernt"],
  platform_native: ["Created here", "Hier erstellt"],
};

const AUTOMATION_DE: Record<string, string> = {
  octryx_requested: "Octryx angefordert",
  can_start: "Darf starten",
  needs_review: "Prüfung nötig",
  direct: "Direkt",
  blocked: "Blockiert",
  human_only: "Nur Menschen",
};

const KEYS = Object.keys(NAMES) as WorkFilterKey[];

export function filterName(locale: Locale, key: WorkFilterKey): string {
  return text(locale, NAMES[key][0], NAMES[key][1]);
}

/** The shown name of a filter value; statuses, projects, labels, versions and sprints are the team's own data. */
export function filterValueText(locale: Locale, key: WorkFilterKey, value: string, words: WorkFilterWords): string {
  if (key === "assignees") return words.assigneeLabels[value] || value;
  if (key === "sourceType") return sourceText(locale, value);
  if (key === "workState") return workStateText(locale, workStateKey(value), workStateLabel(value, words.workflows));
  if (key === "syncState") return SYNC[value] ? text(locale, SYNC[value][0], SYNC[value][1]) : value;
  if (key === "automationMode") {
    const english = WORK_AUTOMATION_FILTERS.find((entry) => entry.value === value)?.label ?? value;
    return text(locale, english, AUTOMATION_DE[value] ?? english);
  }
  return value;
}

/** One chip per set filter value; `without` is every filter except that value. */
export function workFilterChips(locale: Locale, filters: WorkFilters, words: WorkFilterWords): WorkFilterChip[] {
  return KEYS.flatMap((key) => {
    const current = filters[key];
    const values = Array.isArray(current) ? current : [current].filter(Boolean);
    return values.map((value) => ({
      id: `${key}:${value}`,
      label: `${filterName(locale, key)}: ${filterValueText(locale, key, value, words)}`,
      without: { ...filters, [key]: Array.isArray(current) ? current.filter((entry) => entry !== value) : "" },
    }));
  });
}
