import { text, type Locale } from "../../i18n/index";
import { modelStartError } from "../../features/workflowRun/runModelModel";
import type { RuntimeTargetOption } from "../../features/workflowRun/runtimeTargetModel";
import { followUpFailure, runStopText, SAMPLE_RUN_LABEL, SAMPLE_RUN_TEXT } from "../../features/workflowRun/workflowRunModel";
import { EMERGENCY_STOP, runFlagText, runStatusLabel } from "../../features/workflowRun/workflowRunStatus";
import type { RunRow } from "../../features/workflowRun/workflowRunTypes";
import { cascadeNote, limitsSaveError } from "./workItemLimitsModel";
import { ADVANCED_FIELDS, startRunBlockedReason, targetHelp } from "./workItemRunStartModel";
import type { RunNextStep } from "./workItemRunsModel";

type AdvancedKey = keyof typeof ADVANCED_FIELDS;
export type FieldText = { label: string; hint: string; placeholder: string };

const FIELDS_DE: Record<AdvancedKey, FieldText> = {
  repository: {
    label: "Repository",
    hint: "Leer lassen, um das Repository des Vorgangs oder des Workspace zu verwenden.",
    placeholder: "z. B. anbieter:TEAM/payments-api",
  },
  branch: {
    label: "Zu prüfender Branch",
    hint: "Nur für Workflows vom Typ „Review & PR“.",
    placeholder: "z. B. feature/PROJ-123-login-fix",
  },
  loopLimit: {
    label: "Runden pro Schleife",
    hint: "Wie oft sich eine Schleife in Läufen dieses Vorgangs wiederholen darf. Leer lassen für das Limit des Workflows.",
    placeholder: "z. B. 3",
  },
  costBudget: {
    label: "Kostenbudget (USD)",
    hint: "Ein Lauf dieses Vorgangs pausiert, sobald seine Modellkosten diesen Betrag erreichen. Leer lassen für das Budget des Workflows.",
    placeholder: "z. B. 5",
  },
};

export const advancedField = (locale: Locale, key: AdvancedKey): FieldText => (locale === "de" ? FIELDS_DE : ADVANCED_FIELDS)[key];

export function runBlockedReason(locale: Locale, workflowKey: string, busy: boolean, projectId: string | null | undefined): string | null {
  const reason = startRunBlockedReason(workflowKey, busy, projectId);
  if (!reason || locale !== "de") return reason;
  if (busy) return "Wird gestartet…";
  if (!projectId) return "Dieser Vorgang hat keinen Workspace: Für einen Lauf zuerst einem Workspace zuordnen";
  return "Zuerst einen Workflow wählen";
}

/** The server's own help sentence stays as sent; only the offline fallback is ours. */
export function targetHelpText(locale: Locale, option: RuntimeTargetOption | null): string {
  const help = targetHelp(option);
  const own = typeof option?.help === "string" && option.help.trim();
  return help && !own ? text(locale, help, "Dieses Gerät ist offline; der Lauf wartet darauf.") : help;
}

const MODEL_REFUSALS_DE: Record<string, string> = {
  device_model_not_allowed: "Dieses Modell ist für diese Route im Workspace nicht erlaubt. Ein anderes oder „Automatic“ wählen.",
  runtime_profile_unavailable: "Dieses Gerät bietet diese Route nicht an. Unter „Run on“ ein anderes Gerät oder eine andere Route wählen.",
  runtime_target_invalid: "Der Ausführungsort ist nicht mehr gültig. Unter „Run on“ erneut wählen.",
};

const codeOf = (error: unknown) => String((error as { code?: string | null } | null)?.code ?? "");

export function modelRefusal(locale: Locale, error: unknown): string | null {
  const refusal = modelStartError(error);
  return refusal && locale === "de" ? MODEL_REFUSALS_DE[codeOf(error)] ?? refusal : refusal;
}

export function costError(locale: Locale, draft: string, error: string): string {
  if (locale !== "de") return error;
  const value = Number(draft.trim().replace(",", "."));
  return Number.isFinite(value) && value > 0
    ? "Höchstens zwei Nachkommastellen verwenden, zum Beispiel 12.50."
    : "Einen Betrag über 0 eingeben, zum Beispiel 5 oder 12.50.";
}

export function cascadeText(locale: Locale, saved: number, failed: readonly string[]): string {
  if (locale !== "de") return cascadeNote(saved, failed);
  const took = saved === 1 ? "1 untergeordneten Vorgang" : `${saved} untergeordnete Vorgänge`;
  return `Hier und für ${took} gespeichert${failed.length ? `; nicht gespeichert für ${failed.join(", ")}` : ""}.`;
}

export function limitsError(locale: Locale, error: unknown): string {
  if (locale !== "de") return limitsSaveError(error);
  const { status } = (error ?? {}) as { status?: number };
  const code = codeOf(error);
  if (code === "invalid_run_limits" || status === 422) {
    return "Der Server hat diese Limits nicht angenommen: Runden sind eine ganze Zahl ab 1, das Budget ein Betrag über 0.";
  }
  if (code === "work_item_scope" || status === 403) return "Sie sind kein Mitglied des Workspace dieses Vorgangs.";
  if (code === "unknown_work_item" || status === 404) return "Diesen Vorgang gibt es nicht mehr.";
  return "Die Lauflimits konnten nicht gespeichert werden. Bitte erneut versuchen.";
}

const STATUS_DE: Record<string, string> = {
  running: "Läuft", waiting: "Wartet", paused: "Pausiert", completed: "Abgeschlossen", stopped: "Gestoppt", failed: "Fehlgeschlagen",
};

const WAITING_DE: Record<string, string> = {
  waiting_for_reply: "Wartet auf Ihre Antwort",
  awaiting_confirmation: "Wartet auf Ihre Bestätigung",
  awaiting_approval: "Wartet auf eine Freigabe",
  watching: "Wartet auf einen externen Status",
  sub_workflow: "Wartet auf einen Unter-Workflow",
  awaiting_tool_approval: "Wartet auf Ihre Erlaubnis für den nächsten Schritt",
  awaiting_review: "Die unabhängige Prüfung der Änderung läuft",
  waiting_for_device: "Wartet auf das Gerät",
  awaiting_device: "Wartet auf das Gerät",
  functional_acceptance: "Wartet auf die fachliche Abnahme",
  audience_receipt: "Wartet auf die Zugriffsprüfung durch die Zielgruppe",
};

const WAITING_REASON_DE: Record<string, string> = {
  github_actions_unreadable: "Wartet auf CI · Lesezugriff auf Repository und GitHub Actions prüfen",
  model_service_retry: "Neuer Versuch nach einem Fehler des Modelldienstes",
  spec_approval: "Wartet auf die Freigabe der Spezifikation",
  product_owner_approval: "Wartet auf die Produktverantwortung",
};

/** A pause names its precise cause in the server vocabulary, so German adds the status around it. */
export function runStatus(locale: Locale, run: RunRow): string {
  const english = runStatusLabel(run);
  if (locale !== "de") return english;
  if (run.status === "waiting") {
    return WAITING_REASON_DE[run.waiting_reason ?? ""] ?? WAITING_DE[run.waiting_kind ?? ""] ?? STATUS_DE.waiting;
  }
  if (run.status === "paused" && run.pause_reason === EMERGENCY_STOP) return "Durch Not-Stopp angehalten";
  if (run.status === "paused") return english.replace(/^Paused/, STATUS_DE.paused);
  if (run.status === "completed") return english.replace(/^Completed/, STATUS_DE.completed);
  return STATUS_DE[run.status] ?? english;
}

export function runFlag(locale: Locale, run: RunRow): string | null {
  const flag = runFlagText(run);
  return flag && text(locale, flag, run.status === "paused" ? "Lauf pausiert" : "Lauf wartet");
}

export function runStop(locale: Locale, run: RunRow): string | null {
  const stop = runStopText(run);
  return stop && text(locale, stop, `Gestoppt: ${run.stop_reason ?? ""}`);
}

export function followUp(locale: Locale, run: RunRow): { text: string; needsDevice: boolean } | null {
  const failure = followUpFailure(run);
  const failed = run.follow_up_failed;
  if (!failure || !failed || locale !== "de") return failure;
  const reason = (failed.message ?? "").trim();
  const workflow = failed.workflow_key ? `„${failed.workflow_key}“` : "der Folge-Workflow";
  return { ...failure, text: `Die Triage ist fertig, aber ${workflow} wurde nicht gestartet${reason ? `: ${reason}` : "."}` };
}

const NEXT_DE: Record<string, string> = {
  "Review the spec": "Spezifikation prüfen",
  "Open the chat": "Chat öffnen",
  "Open paused run": "Pausierten Lauf öffnen",
  "Open decision": "Entscheidung öffnen",
};

export const nextStepLabel = (locale: Locale, next: RunNextStep) => text(locale, next.label, NEXT_DE[next.label] ?? next.label);

export const sampleRun = (locale: Locale) => ({
  label: text(locale, SAMPLE_RUN_LABEL, "Beispiellauf"),
  title: text(locale, SAMPLE_RUN_TEXT, "Ein Beispiellauf: ein echter Lauf aus einer anderen Installation, der in diese Demo importiert wurde."),
});
