// One intake run in the chosen language. The shared run model decides the outcome and its tone; codes and messages
// from the source stay as sent.
import type { Locale } from "../../../i18n/index";
import {
  runAutomationText, runCountsText, runOutcome, type IntakeRun, type RunOutcome,
} from "../../../features/work/workIntakeRunsModel";

type Summary = Record<string, unknown>;

const STATUS_DE: Record<string, string> = {
  completed: "abgeschlossen", failed: "fehlgeschlagen", refused: "abgelehnt", blocked: "blockiert", running: "läuft",
  queued: "in Warteschlange", pending: "ausstehend", cancelled: "abgebrochen", preview: "Vorschau",
};
const TRIGGER_DE: Record<string, string> = { manual: "manuell", scheduled: "geplant", "trigger not reported": "Auslöser nicht gemeldet" };
const AUTOMATION_DE: Record<string, string> = {
  direct: "Agent darf starten", needs_review: "Agent darf vorschlagen", human_only: "nur Menschen",
};
const unbalancedDe = (source: string) =>
  `die eigene ${source ? "JQL" : "Abfrage"} des Eingangs hat unausgeglichene Klammern oder Anführungszeichen und wurde deshalb nicht an ${source || "die Quelle"} gesendet`;

const record = (value: unknown): Summary => (typeof value === "object" && value !== null && !Array.isArray(value) ? value as Summary : {});
const words = (value: unknown) => (typeof value === "string" ? value.trim() : "");
const count = (value: unknown): number | null => (typeof value === "number" && Number.isFinite(value) ? value : null);

export const statusText = (status: string, locale: Locale) =>
  (locale === "de" ? STATUS_DE[status] : undefined) ?? status.replace(/_/g, " ");
export const triggerText = (trigger: string, locale: Locale) => (locale === "de" ? TRIGGER_DE[trigger] : undefined) ?? trigger;

export function pendingRunText(summary: Summary, english: string, locale: Locale): string {
  if (locale !== "de") return english;
  const pending = count(summary.pending_next_run);
  if (pending !== null && pending > 0) return `${pending} für den nächsten Lauf offen`;
  return summary.more_pending === true ? "weitere für den nächsten Lauf offen" : "0";
}

export function countsText(summary: Summary, locale: Locale): string {
  if (locale !== "de") return runCountsText(summary);
  const returned = count(record(summary.source).returned);
  const after = count(summary.total_after_filter);
  const pending = pendingRunText(summary, "", locale);
  return [
    count(summary.imported) !== null ? `${summary.imported} importiert` : "",
    count(summary.updated) !== null ? `${summary.updated} aktualisiert` : "",
    count(summary.unchanged) !== null ? `${summary.unchanged} unverändert` : "",
    pending === "0" ? "" : pending,
    returned !== null && after !== null && returned > after ? `${returned - after} durch die Filter des Eingangs ausgelassen` : "",
  ].filter(Boolean).join(" · ");
}

export function automationText(summary: Summary, locale: Locale): string {
  const english = runAutomationText(summary);
  if (locale !== "de" || !english) return english;
  const automation = record(summary.automation);
  const labels = (automation.labels as unknown[]).map(String).filter(Boolean).join(", ");
  return `${automation.matching} mit Label ${labels} – ${AUTOMATION_DE[words(automation.mode)] ?? AUTOMATION_DE.needs_review}`;
}

function detailDe(run: IntakeRun, outcome: RunOutcome, source: string): string | null {
  const summary = run.summary;
  const projectWord = source ? `${source}-Projekte` : "Projekte";
  if (outcome.label === "refused") {
    const projects = Array.isArray(summary.projects) ? summary.projects.map(String).filter(Boolean) : [];
    return `Die ${projectWord} des Eingangs${projects.length ? ` (${projects.join(", ")})` : ""} liegen außerhalb der erlaubten ${projectWord} dieses Workspace, daher wurde nichts abgerufen. Schränke die Projekte des Eingangs ein oder erweitere die Freigabeliste unter Workspace-Einstellungen → Verbindungen${source ? ` → ${source}` : ""}.`;
  }
  if (outcome.label === "blocked") {
    const reason = words(summary.block_reason) || words(record(summary.source).reason);
    return reason === "jql_unbalanced" ? unbalancedDe(source) : reason || "der Lauf wurde blockiert";
  }
  if (outcome.label === "completed" && outcome.detail) return `Vorgänge außerhalb der erlaubten ${projectWord} des Workspace wurden ausgelassen.`;
  return outcome.detail;
}

/** `source` is the name of the intake's source; without one the texts stay neutral. */
export function outcomeText(run: IntakeRun, locale: Locale, source = ""): RunOutcome {
  const outcome: RunOutcome = run.mode === "preview" && run.status === "completed"
    ? { label: "preview", tone: "neutral", detail: null } : runOutcome(run, source);
  return locale === "de" ? { ...outcome, label: statusText(outcome.label, locale), detail: detailDe(run, outcome, source) } : outcome;
}
