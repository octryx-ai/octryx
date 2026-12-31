import { text, type Locale } from "../../i18n/index";
import { sourceLabel } from "./incident/workSourceModel";
import { automationReasonText } from "./workAutomationText";
import { SHARED_WORK_STATES, workStateKey } from "./workBoardColumns";
import { stillReason } from "./workItemAttention";
import { workItemExceptions, type WorkException } from "./workItemExceptions";
import { ourStateLabel } from "./workItemState";
import type { WorkItem } from "./workItemTypes";
import { personLabel } from "./workPeople";
import type { WorkWorkflowDefinition } from "../../features/work/workSyncWorkflowTypes";

const STATES_DE: Record<string, string> = {
  intake: "Eingang",
  clarification: "Klärung",
  ready_for_plan: "Bereit für Plan",
  planning: "Planung",
  plan_review: "Planprüfung",
  ready_for_development: "Bereit für Entwicklung",
  development: "Entwicklung",
  validation: "Validierung",
  review: "Prüfung",
  changes_requested: "Änderungen angefordert",
  ready_to_merge: "Bereit zum Merge",
  done: "Erledigt",
  blocked: "Blockiert",
  rejected: "Abgelehnt",
};

const EXCEPTIONS_DE: Record<string, string> = {
  Blocked: "Blockiert",
  Rejected: "Abgelehnt",
  "Agent may start": "Agent darf starten",
  "Agent may start · review": "Agent darf starten · Prüfung",
  "Sync conflict": "Synchronisierungskonflikt",
  "Sync failed": "Synchronisierung fehlgeschlagen",
  "Status not mapped": "Status nicht zugeordnet",
};
const REMOVED_FROM_FILTER = "Removed from the ";

const REASONS_DE: Record<string, string> = {
  missing_description: "Keine Beschreibung",
  missing_acceptance_criteria: "Keine Akzeptanzkriterien",
  missing_repository_evidence: "Kein Repository genannt",
  "work_state:done": "Bereits erledigt",
  "sync_state:removed_from_source_filter": "Aus dem Quellfilter entfernt",
  "sync_state:failed": "Synchronisierung fehlgeschlagen",
};

const STATUSES_DE: Record<string, string> = {
  draft: "Entwurf",
  ready_for_review: "Bereit zur Prüfung",
  needs_clarification: "Klärung nötig",
  approved: "Genehmigt",
  rejected: "Abgelehnt",
  superseded: "Ersetzt",
  planned: "Geplant",
  in_progress: "In Arbeit",
  blocked: "Blockiert",
  done: "Erledigt",
  open: "Offen",
  merged: "Gemergt",
  closed: "Geschlossen",
  running: "Läuft",
  passed: "Bestanden",
  failed: "Fehlgeschlagen",
  "build not captured": "Build nicht erfasst",
};

const known = (table: Record<string, string>, key: string): string | null =>
  (Object.prototype.hasOwnProperty.call(table, key) ? table[key] : null);

/** A label a workflow gives a state itself is the team's own wording and is never translated. */
export function workStateText(locale: Locale, key: string, label: string): string {
  const shared = SHARED_WORK_STATES.find((state) => state.key === key);
  return locale === "de" && shared?.label === label ? known(STATES_DE, key) ?? label : label;
}

export function itemStateText(locale: Locale, item: Pick<WorkItem, "work_state">, workflows: WorkWorkflowDefinition[]): string {
  return workStateText(locale, workStateKey(item.work_state), ourStateLabel(item, workflows));
}

export function exceptionText(locale: Locale, exception: WorkException): string {
  if (locale === "en") return exception.label;
  if (exception.label.startsWith(REMOVED_FROM_FILTER)) return "Aus dem Quellfilter entfernt";
  return known(EXCEPTIONS_DE, exception.label) ?? exception.label;
}

function reasonDe(code: string): string {
  const key = String(code || "").trim();
  const excluded = key.match(/^excluded_label:(.+)$/);
  return excluded ? `Durch das Label „${excluded[1]}“ ausgeschlossen` : known(REASONS_DE, key) ?? automationReasonText(key);
}

/** stillReason in the chosen language; a code without a German text keeps its words. */
export function stillReasonText(locale: Locale, item: WorkItem): string {
  if (locale === "en") return stillReason(item);
  const keys = workItemExceptions(item).map((entry) => entry.key);
  const eligibility = item.automation_eligibility;
  const reasons = (codes: string[] | undefined) => (codes || []).map(reasonDe).filter(Boolean).join(" · ");
  if (keys.includes("blocked")) return reasons(eligibility?.blocking_reasons) || "Kein Grund erfasst";
  return keys.includes("review") ? reasons(eligibility?.review_reasons) : "";
}

export function assigneeText(locale: Locale, item: WorkItem): string {
  return personLabel(item.assignee, item.assignee_display) || text(locale, "Unassigned", "Nicht zugewiesen");
}

export function sourceText(locale: Locale, source: string): string {
  if (locale === "de" && source === "platform") return "Plattform";
  if (locale === "de" && source === "unknown") return "Unbekannte Quelle";
  return sourceLabel(source);
}

/** A status code in words; a value outside the vocabulary is shown as it is. */
export function statusBadgeText(locale: Locale, value: string): string {
  return (locale === "de" ? known(STATUSES_DE, value.toLowerCase()) : null) ?? value.replaceAll("_", " ");
}
