import { formatLocaleDateTime, localTimeZone, text, type Locale } from "../../i18n/index";
import type { WorkWorkflowDefinition } from "../../features/work/workSyncWorkflowTypes";
import { isNativeSource, sourceBeforeNoun, sourceInText, sourceLabel, sourceTabLabel } from "./incident/workSourceModel";
import { automationModeText, automationPolicySourceText, automationReasonText } from "./workAutomationText";
import { workStateKey, workStateLabel } from "./workBoardColumns";
import { workItemDetailStatus, workItemExceptions, type WorkException } from "./workItemExceptions";
import type { WorkItem } from "./workItemTypes";
import { personLabel } from "./workPeople";

type SourceType = string | null | undefined;

export function itemTime(locale: Locale, value: string | null | undefined): string {
  if (!value) return text(locale, "Never", "Nie");
  return formatLocaleDateTime(locale, value, localTimeZone(), value);
}

const STATES_DE: Record<string, string> = {
  intake: "Eingang",
  clarification: "Klärung",
  ready_for_plan: "Bereit für den Plan",
  planning: "Planung",
  plan_review: "Planprüfung",
  ready_for_development: "Bereit für die Entwicklung",
  development: "Entwicklung",
  validation: "Validierung",
  review: "Review",
  changes_requested: "Änderungen angefordert",
  ready_to_merge: "Bereit zum Mergen",
  done: "Erledigt",
  blocked: "Blockiert",
  rejected: "Abgelehnt",
};

/** A label the workflow's author wrote stays as written; only the shared vocabulary is translated. */
export function stateText(locale: Locale, value: string | null | undefined, workflows: WorkWorkflowDefinition[] = []): string {
  const label = workStateLabel(value, workflows);
  const shared = STATES_DE[workStateKey(value)];
  return locale === "de" && shared && label === workStateLabel(value) ? shared : label;
}

export function assigneeText(locale: Locale, item: WorkItem): string {
  return personLabel(item.assignee, item.assignee_display) || text(locale, "Unassigned", "Nicht zugewiesen");
}

/** The detail's tab: a named external system, else just "Source". */
export function sourceTabText(locale: Locale, sourceType: SourceType): string {
  const label = sourceTabLabel(sourceType);
  return label === "Source" ? text(locale, label, "Quelle") : label;
}

const namedSource = (sourceType: SourceType) => sourceBeforeNoun(sourceType) !== "source";

/** The source inside a German sentence, in the case the sentence needs. */
export function germanSource(sourceType: SourceType): { nominative: string; dative: string } {
  const name = sourceInText(sourceType);
  return namedSource(sourceType) ? { nominative: name, dative: name } : { nominative: "die Quelle", dative: "der Quelle" };
}

function exceptionDe(item: WorkItem, exception: WorkException): string {
  if (exception.key === "blocked") return STATES_DE.blocked;
  if (exception.key === "rejected") return STATES_DE.rejected;
  if (exception.key === "review") return "Agent darf starten · Prüfung nötig";
  if (exception.key === "agent") return "Agent darf starten";
  if (exception.key === "unmapped") return "Status nicht zugeordnet";
  const sync = String(item.sync_state || "").trim().toLowerCase();
  if (sync === "conflict") return "Synchronisationskonflikt";
  if (sync === "removed_from_source_filter") {
    return namedSource(item.source_type) ? `Nicht mehr im Filter von ${sourceLabel(item.source_type)}` : "Nicht mehr im Quellfilter";
  }
  return "Synchronisation fehlgeschlagen";
}

export function itemExceptions(locale: Locale, item: WorkItem): WorkException[] {
  const exceptions = workItemExceptions(item);
  return locale === "de" ? exceptions.map((entry) => ({ ...entry, label: exceptionDe(item, entry) })) : exceptions;
}

export function sourceStatusText(locale: Locale, item: WorkItem): string {
  if (locale !== "de") return workItemDetailStatus(item);
  const status = String(item.source_status || "").trim().replaceAll("_", " ");
  const missing = isNativeSource(item.source_type) ? "" : `Kein Status aus ${germanSource(item.source_type).dative}`;
  const source = namedSource(item.source_type) ? sourceLabel(item.source_type) : "Quelle";
  return [status ? `${source}: ${status}` : missing, stateText(locale, item.work_state),
    item.priority ? `Priorität ${item.priority}` : ""].filter(Boolean).join(" · ");
}

const MODES_DE: Record<string, string> = {
  human_only: "Nur Menschen",
  needs_review: "Nur vorschlagen",
  direct: "Agent darf starten",
  blocked: "Blockiert",
};

const REASONS_DE: Record<string, string> = {
  missing_description: "Keine Beschreibung",
  missing_acceptance_criteria: "Keine Akzeptanzkriterien",
  missing_repository_evidence: "Kein Repository genannt",
  "work_state:done": "Bereits erledigt",
  "sync_state:removed_from_source_filter": "Nicht mehr im Quellfilter",
  "sync_state:failed": "Synchronisation fehlgeschlagen",
};

const POLICY_SOURCES_DE: Record<string, string> = { sync_config: "Intake-Einstellungen", default: "Standardregeln" };

export function automationMode(locale: Locale, mode: string | null | undefined): string {
  return (locale === "de" && MODES_DE[String(mode || "").trim()]) || automationModeText(mode);
}

export function automationReasons(locale: Locale, reasons: string[] | null | undefined): string[] {
  return (reasons || []).map((reason) => {
    if (locale !== "de") return automationReasonText(reason);
    const key = String(reason || "").trim();
    const excluded = /^excluded_label:(.+)$/.exec(key);
    if (excluded) return `Durch das Label „${excluded[1]}“ ausgeschlossen`;
    return REASONS_DE[key] ?? automationReasonText(reason);
  }).filter(Boolean);
}

export function automationPolicySource(locale: Locale, source: string | null | undefined): string {
  return (locale === "de" && POLICY_SOURCES_DE[String(source || "").trim()]) || automationPolicySourceText(source);
}
