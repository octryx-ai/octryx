// Plan wording in both languages. English comes from planStatus.ts and workPlanListModel.ts, the one vocabulary the
// other areas read; a status without a German name reads as its recorded value.
import { formatLocaleDateTime, localTimeZone, text, type Locale } from "../../i18n/index";
import type { StatusTone } from "../../layout/StatusLabel";
import { PLAN_STATUS, planStatusLabel } from "./planStatus";
import {
  planListEmptyState, reviewDemandText, type WorkPlanEmptyState, type WorkPlanListFilter, type WorkPlanListMode,
} from "./workPlanListModel";

const STATUS_DE = new Map<string, string>([
  [PLAN_STATUS.readyForReview, "Wartet auf Prüfung"],
  [PLAN_STATUS.needsClarification, "Klärung nötig · wartet auf Autor"],
  [PLAN_STATUS.draft, "Entwurf"],
  [PLAN_STATUS.approved, "Freigegeben"],
  [PLAN_STATUS.rejected, "Abgelehnt"],
  [PLAN_STATUS.superseded, "Ersetzt"],
]);

const TONES = new Map<string, StatusTone>([
  [PLAN_STATUS.readyForReview, "attention"],
  [PLAN_STATUS.needsClarification, "attention"],
  [PLAN_STATUS.approved, "success"],
  [PLAN_STATUS.rejected, "problem"],
]);

const NEXT_STEPS = new Map<string, [string, string]>([
  [PLAN_STATUS.readyForReview, ["Next: a reviewer decides", "Nächster Schritt: Prüfer entscheidet"]],
  [PLAN_STATUS.needsClarification, ["Next: answer the open questions", "Nächster Schritt: offene Fragen beantworten"]],
  [PLAN_STATUS.draft, ["Next: check the draft and decide", "Nächster Schritt: Entwurf prüfen und entscheiden"]],
  [PLAN_STATUS.approved, ["Next: start the work from the work item", "Nächster Schritt: Arbeit im Vorgang starten"]],
  [PLAN_STATUS.rejected, ["Next: generate a new version", "Nächster Schritt: neue Version erstellen"]],
  [PLAN_STATUS.superseded, ["A newer version replaces this one", "Eine neuere Version ersetzt diese"]],
]);

const PROBLEMS_DE = new Map<string, string>([
  ["Change Plans could not be loaded.", "Die Änderungspläne konnten nicht geladen werden."],
  ["More Change Plans could not be loaded.", "Weitere Änderungspläne konnten nicht geladen werden."],
  ["Failed to load Change Plans", "Die Änderungspläne konnten nicht geladen werden."],
  ["Failed to generate Change Plan", "Der Änderungsplan konnte nicht erstellt werden."],
  ["Failed to update Change Plan", "Der Änderungsplan konnte nicht aktualisiert werden."],
]);

export function planStatusText(locale: Locale, status: string): string {
  if (locale !== "de") return planStatusLabel(status);
  return STATUS_DE.get(status) ?? (status ? planStatusLabel(status) : "Kein Status");
}

/** The recorded status word of one version, as the plan detail shows it. */
export function planStatusWord(locale: Locale, status: string): string {
  return locale === "de" ? planStatusText(locale, status) : status.replaceAll("_", " ");
}

export const planStatusTone = (status: string): StatusTone => TONES.get(status) ?? "neutral";

/** What happens next with a plan in this status; "" for a status this app does not know. */
export function planNextStep(locale: Locale, status: string): string {
  const step = NEXT_STEPS.get(status);
  return step ? text(locale, step[0], step[1]) : "";
}

export function planTime(locale: Locale, value: string | null | undefined): string {
  return value ? formatLocaleDateTime(locale, value, localTimeZone(), value) : text(locale, "Never", "Nie");
}

/** A problem this app words itself; a server's message is shown as it came. */
export function planProblemText(locale: Locale, message: string): string {
  return locale === "de" ? PROBLEMS_DE.get(message) ?? message : message;
}

export function planDemandText(locale: Locale, counts: Record<string, number>): string {
  if (locale !== "de") return reviewDemandText(counts);
  const waiting = counts[PLAN_STATUS.readyForReview] ?? 0;
  if (waiting === 0) return "Kein Änderungsplan wartet auf eine Entscheidung.";
  return waiting === 1 ? "1 Änderungsplan wartet auf eine Entscheidung."
    : `${waiting} Änderungspläne warten auf eine Entscheidung.`;
}

export function planEmptyText(locale: Locale, mode: WorkPlanListMode, filter: WorkPlanListFilter): WorkPlanEmptyState {
  const english = planListEmptyState(mode, filter);
  if (locale !== "de") return english;
  if (mode === "reviews") {
    return { ...english, title: "Kein Änderungsplan wartet auf Prüfung.",
      body: "Pläne erscheinen hier, sobald sie zur Entscheidung bereit sind." };
  }
  if (filter.status) {
    return { ...english, title: `Keine Änderungspläne mit Status „${planStatusText(locale, filter.status)}“.`,
      body: "Wählen Sie einen anderen Status oder zeigen Sie alle Änderungspläne." };
  }
  return { ...english, title: "Noch keine Pläne.", body: "Pläne entstehen aus einem Vorgang." };
}

export function openQuestionsText(locale: Locale, count: number): string {
  return text(locale, `${count} open question${count === 1 ? "" : "s"}`, `${count} offene ${count === 1 ? "Frage" : "Fragen"}`);
}
