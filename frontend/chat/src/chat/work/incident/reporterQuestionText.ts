import { issuePack, issueName } from "../../../providers/workSources";
import { presentation } from "../../../providers/presentation";
import type { Locale } from "../../../i18n/index";
import {
  askReporterRefusalText,
  readAskReporterAnswer,
  reporterQuestionText,
  skipReasonText,
  type ReporterQuestion,
} from "../../../features/securityControls/securityControlsModel";

// German for the reporter-question states; the English words are the shared model's own.

const SKIP_DE: Record<string, string> = {
  no_open_questions: "die Analyse hat keine offenen Fragen",
  ask_reporter_off: "Rückfragen an die meldende Person sind für diesen Workspace ausgeschaltet",
  ...presentation("reporterErrorsDe"),
  no_workflow: "der Vorgang hat keinen Workflow",
  already_posted: "die Fragen wurden bereits gesendet",
  secret_detected: "die Fragen enthalten geheime Daten und werden nie gesendet",
  nothing_proposed: "es gibt keine vorgeschlagenen Fragen zum Senden",
};

function skipReason(locale: Locale, reason: string): string {
  if (locale !== "de") return skipReasonText(reason);
  if (SKIP_DE[reason]) return SKIP_DE[reason];
  const http = issuePack?.issue?.httpError.exec(reason);
  if (http) return http[1].startsWith("5") ? `${issueName} hat nicht geantwortet (HTTP ${http[1]})` : `${issueName} hat mit Fehler ${http[1]} geantwortet`;
  return reason ? `die Fragen konnten nicht in ${issueName} veröffentlicht werden` : "der Server hat keinen Grund genannt";
}

const count = (questions: number) => (questions === 1 ? "1 Frage" : `${questions} Fragen`);

export function questionState(locale: Locale, question: ReporterQuestion | null): string | null {
  if (!question || locale !== "de") return reporterQuestionText(question);
  if (question.state === "proposed") {
    return `Von einer automatischen Analyse vorgeschlagen: Nichts wurde veröffentlicht. ${count(question.questions)} ${question.questions === 1 ? "wartet" : "warten"} darauf, von einer Person gesendet zu werden.`;
  }
  if (question.state === "posted") return `In ${issueName} an die meldende Person gesendet (${count(question.questions)}).`;
  return `Nicht gesendet: ${skipReason(locale, question.reason)}.`;
}

const isRecord = (value: unknown): value is Record<string, unknown> =>
  typeof value === "object" && value !== null && !Array.isArray(value);

/** Null when the questions were sent. */
export function attemptText(locale: Locale, payload: unknown): string | null {
  const english = readAskReporterAnswer(payload).attempt;
  if (!english || locale !== "de") return english;
  const attempt = isRecord(payload) && isRecord(payload.attempt) ? payload.attempt : {};
  return `Nicht gesendet: ${skipReason(locale, typeof attempt.reason === "string" ? attempt.reason.trim() : "")}.`;
}

export function askRefusal(locale: Locale, error: unknown): string {
  if (locale !== "de") return askReporterRefusalText(error);
  const record = isRecord(error) ? error : null;
  if (record?.code === "analysis_not_found" || record?.status === 404) return "Nicht gesendet: Diese Analyse gibt es nicht mehr. Bitte den Vorgang neu laden.";
  if (record?.status === 403) return "Nicht gesendet: Für Rückfragen zu diesem Vorgang fehlt die Berechtigung.";
  return `Nicht gesendet: ${error instanceof Error && error.message ? error.message : "die Anfrage ist fehlgeschlagen"}.`;
}
