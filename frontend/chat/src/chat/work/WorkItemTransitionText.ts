import { text, type Locale } from "../../i18n/index";
import type { WorkStateEvent, WorkTransitionPreview, WorkWorkflowDefinition } from "../../features/work/workSyncWorkflowTypes";
import { SYNC_MODE_EXECUTE, syncModeOf } from "../../features/work/syncNames";
import { isNamedSource, isNativeSource, sourceInText } from "./incident/workSourceModel";
import type { WorkItem } from "./workItemTypes";
import { germanSource } from "./WorkItemDetailText";
import {
  sourceEffectText, transitionPlan, transitionRefusal, transitionResultText, type SourceEffect, type TransitionPlan,
} from "./workTransitionModel";

type SyncPreview = WorkTransitionPreview["source_sync_preview"];
type Execution = Record<string, unknown> | null;

const named = (value: unknown) => (typeof value === "string" && value.trim() ? value.trim() : null);
const listed = (value: unknown) => (Array.isArray(value) ? value.map(String).filter(Boolean) : []);
const sentenceStart = (value: string) => value.charAt(0).toUpperCase() + value.slice(1);

type SourceType = string | null | undefined;
const intoSource = (sourceType: SourceType) => (isNamedSource(sourceType) ? `nach ${sourceInText(sourceType)}` : "in die Quelle");

function outsideScopeDe(sourceType: SourceType): string {
  const prefix = isNamedSource(sourceType) ? `${sourceInText(sourceType)}-` : "";
  return `Das ${prefix}Projekt dieses Vorgangs gehört nicht zu den erlaubten ${prefix}Projekten des Workspace.`;
}

function effectDe(effect: SyncPreview["effects"][number], sync: SyncPreview, english: SourceEffect, sourceType: SourceType): SourceEffect {
  const { kind } = english;
  if (kind === "comment") return { kind, text: english.text.replace(/^Comment: /, "Kommentar: ") };
  if (kind !== "status") return english;
  const facts = effect as { value?: unknown; target_status?: unknown; transition?: unknown };
  const target = named(facts.target_status) ?? named(sync.target_status);
  const transition = named(facts.transition) ?? named(sync.transition);
  if (target) return { kind, text: `Status → ${target}${transition ? ` (über den Übergang „${transition}“)` : ""}` };
  const value = named(facts.value);
  if (transition && (!value || value === transition)) {
    return { kind, text: `Übergang „${transition}“ (${germanSource(sourceType).nominative} bestimmt den neuen Status)` };
  }
  return { kind, text: `Status → ${value ?? ""}` };
}

function localReasonDe(item: WorkItem, workflow: WorkWorkflowDefinition | null, sync: SyncPreview): string {
  if (isNativeSource(item.source_type)) return "Dies ist ein nativer Vorgang, daher ändert sich nur Octryx.";
  const { dative } = germanSource(item.source_type);
  const nothing = `In ${dative} wird nichts geschrieben`;
  if (syncModeOf(workflow?.sync_policy) !== SYNC_MODE_EXECUTE) return `${nothing}: Dieser Workflow läuft nur als Probelauf.`;
  if (!sync.sync_back) return `${nothing}: Für den Zielstatus ist kein Zurückschreiben eingerichtet.`;
  return `${nothing}: Dem Zielstatus ist nichts zugeordnet, was geschrieben würde.`;
}

function blockedDe(sync: SyncPreview, sourceType: SourceType): string {
  const reason = named(sync.blocked_reason);
  if (reason === "scope_not_allowed") {
    return `${outsideScopeDe(sourceType)} Das Anwenden würde abgelehnt und nichts geschrieben.`;
  }
  if (reason) return `Das Anwenden würde abgelehnt (${reason}), es würde nichts geschrieben.`;
  const mapped = named(sync.transition) ?? named(sync.target_status);
  return `${sentenceStart(germanSource(sourceType).nominative)} bietet den zugeordneten Übergang${mapped ? ` „${mapped}“` : ""} im aktuellen Status nicht an. Das Anwenden würde abgelehnt, bevor etwas geschrieben wird.`;
}

/** Decisions always come from `transitionPlan`; German only words them. */
export function transitionPlanIn(
  locale: Locale, item: WorkItem, workflow: WorkWorkflowDefinition | null, preview: WorkTransitionPreview,
): TransitionPlan {
  const plan = transitionPlan(item, workflow, preview);
  if (locale !== "de") return plan;
  const sync = preview.source_sync_preview;
  const reason = preview.conflict?.reason;
  return {
    ...plan,
    effects: plan.effects.map((effect, index) => effectDe(sync.effects[index], sync, effect, item.source_type)),
    localReason: plan.localReason && localReasonDe(item, workflow, sync),
    blocked: plan.blocked && blockedDe(sync, item.source_type),
    conflict: plan.conflict && `${sentenceStart(germanSource(item.source_type).nominative)} hat sich seit der letzten Synchronisation geändert${reason ? ` (${reason})` : ""}: Zuerst den Intake synchronisieren, dann die Vorschau erneut öffnen.`,
  };
}

const refusalsDe = (sourceType: SourceType): Record<string, string> => ({
  preview_stale: `Der Workflow oder das, was er ${intoSource(sourceType)} schreibt, hat sich seit der Vorschau geändert. Es wurde nichts angewendet. Die Vorschau erneut öffnen, um zu sehen, was jetzt geschrieben würde.`,
  workflow_inactive: "Dieser Workflow ist deaktiviert und kann keine Vorgänge verschieben. Einen aktiven Workflow wählen oder die Workspace-Administration um Aktivierung bitten.",
  scope_not_allowed: `${outsideScopeDe(sourceType)} Es wurde nichts ${intoSource(sourceType)} geschrieben.`,
});

export type RefusalView = { text: string; offers: string[] | null };

/** The server's own sentence stays as sent; only the fixed codes and our own fallback are translated. */
export function transitionRefusalIn(locale: Locale, error: unknown, sourceType?: SourceType): RefusalView {
  const refusal = transitionRefusal(error, sourceType);
  if (locale !== "de") return refusal;
  const record = (error && typeof error === "object" ? error : {}) as { code?: unknown; message?: unknown };
  const known = typeof record.code === "string" ? refusalsDe(sourceType)[record.code] : undefined;
  if (known) return { ...refusal, text: known };
  return named(record.message) ? refusal : { ...refusal, text: "Der Übergang wurde nicht angewendet." };
}

export const invalidPreviewText = (locale: Locale) =>
  text(locale, "The transition is not valid.", "Der Übergang ist nicht gültig.");

function executionPartsDe(execution: NonNullable<Execution>, separateComment: boolean): string[] {
  const parts: string[] = [];
  if (execution.mode === "comment_only") parts.push("Kommentar veröffentlicht, Status unverändert");
  else if (execution.transition_name || execution.resulting_status) {
    const status = execution.resulting_status ? ` → ${String(execution.resulting_status)}` : "";
    parts.push(`Übergang „${String(execution.transition_name || "")}“${status}`);
    if (execution.comment_posted) parts.push("Kommentar veröffentlicht");
    else if (separateComment) parts.push("kein Kommentar veröffentlicht");
  }
  const labels = listed(execution.labels_applied);
  if (labels.length) parts.push(`Labels gesetzt: ${labels.join(", ")}`);
  if (execution.labels_failed === true) parts.push("die Labels konnten nicht gesetzt werden");
  return parts;
}

const written = (execution: Execution): execution is NonNullable<Execution> =>
  Boolean(execution) && execution?.status !== "no_driver";

export function transitionResultIn(
  locale: Locale, toLabel: string, preview: WorkTransitionPreview | null | undefined, sourceType: string | null | undefined,
): string {
  if (locale !== "de") return transitionResultText(toLabel, preview, sourceType);
  const execution = (preview?.source_sync_preview?.execution || null) as Execution;
  const { nominative, dative } = germanSource(sourceType);
  const moved = `Verschoben nach ${toLabel}.`;
  if (!written(execution)) return isNativeSource(sourceType) ? moved : `${moved} In ${dative} wurde nichts geschrieben.`;
  return `${moved} ${sentenceStart(nominative)}: ${executionPartsDe(execution, true).join("; ") || "aktualisiert"}.`;
}

export function sourceEffectIn(locale: Locale, event: WorkStateEvent, sourceType: string | null | undefined): string {
  if (locale !== "de" || isNativeSource(sourceType)) return sourceEffectText(event, sourceType);
  const source = sentenceStart(germanSource(sourceType).nominative);
  const execution = (event.source_sync_preview?.execution || null) as Execution;
  if (event.dry_run) return `${source}: nichts geschrieben (Vorschau).`;
  if (!written(execution)) return `${source}: nichts geschrieben.`;
  return `${source}: ${executionPartsDe(execution, false).join(", ") || "aktualisiert"}.`;
}
