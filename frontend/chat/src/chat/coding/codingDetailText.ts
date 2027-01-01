// Session detail sentences that carry a value, in both languages. English comes from its owners (codingEvidenceModel,
// codingReviewSummary, codingPlanLifecycle, codingSessionState); a value without German words stays as recorded.
import { formatLocaleDateTime, formatLocaleNumber, localTimeZone, type Locale } from "../../i18n/index";
import { approvalLabel, validationLabel, validationToolCallLabel } from "./codingEvidenceModel";
import { blockerCountText, reviewSummaryLabel } from "./codingReviewSummary";
import { reviewGerman, validationGerman } from "./codingSessionFactsGerman";
import { sessionsText } from "./codingSessionsGerman";
import type { CodingApprovalEvidence, CodingReviewSummary, CodingValidationEvidence } from "./codingTypes";

const STATUS_GERMAN = new Map<string, string>([
  ["active", "aktiv"], ["running", "läuft"], ["queued", "in Warteschlange"], ["pending", "ausstehend"], ["started", "gestartet"],
  ["completed", "abgeschlossen"], ["success", "erfolgreich"], ["succeeded", "erfolgreich"], ["passed", "bestanden"],
  ["failed", "fehlgeschlagen"], ["error", "Fehler"], ["cancelled", "abgebrochen"], ["skipped", "übersprungen"],
  ["unstable", "instabil"], ["blocked", "blockiert"], ["attention", "Handlungsbedarf"], ["approved", "freigegeben"],
  ["rejected", "abgelehnt"], ["draft", "Entwurf"], ["planned", "geplant"], ["superseded", "ersetzt"],
  ["ready for review", "bereit zur Prüfung"], ["needs clarification", "Klärung nötig"], ["missing", "fehlt"],
  ["prepared", "vorbereitet"], ["partially prepared", "teilweise vorbereitet"], ["prepared empty", "leer vorbereitet"],
  ["not prepared", "nicht vorbereitet"], ["needs checkout", "Checkout nötig"], ["ready", "bereit"],
  ["recorded", "erfasst"], ["imported", "importiert"], ["unknown", "unbekannt"], ["not started", "nicht gestartet"],
  ["PR linked", "PR verknüpft"], ["tool calls recorded", "Tool-Aufrufe erfasst"], ["planned only", "nur geplant"],
  ["not recorded", "nicht erfasst"], ["none recorded", "keine erfasst"], ["no outcome", "ohne Ausgang"],
  ["stale", "veraltet"], ["linked", "verknüpft"], ["replan", "neue Planung"], ["pass", "bestanden"], ["block", "blockiert"],
  ["review required", "Prüfung nötig"], ["not captured", "nicht erfasst"],
]);

/** A status code in words; English and any status without German words read exactly as recorded. */
export function statusText(locale: Locale, status: string): string {
  return locale === "de" ? STATUS_GERMAN.get(status.replaceAll("_", " ")) ?? status : status;
}

export function countText(locale: Locale, value: number): string {
  return locale === "de" ? formatLocaleNumber("de", value) : new Intl.NumberFormat("en-US").format(value);
}

/** A recorded moment: English shows it as recorded, German in the German format. */
export function momentText(locale: Locale, value: string): string {
  return locale === "de" ? formatLocaleDateTime("de", value, localTimeZone(), value) : value;
}

export function validationText(locale: Locale, evidence: CodingValidationEvidence): string {
  return locale === "de" ? validationGerman(evidence) : validationLabel(evidence);
}

export function reviewText(locale: Locale, review: CodingReviewSummary): string {
  return locale === "de" ? reviewGerman(review) : reviewSummaryLabel(review);
}

/** The blocker count without its noun, as the counter shows it. */
export function blockerCounterText(locale: Locale, count: number, review: CodingReviewSummary): string {
  if (locale !== "de") return blockerCountText(count, review, false);
  return review.status === "unavailable" ? `${count} bekannt (Arbeitsprüfung unbekannt)` : String(count);
}

export function toolCallsText(locale: Locale, evidence: CodingValidationEvidence): string | null {
  const { recorded, failed } = evidence.toolCalls;
  if (locale !== "de" || recorded === null) return validationToolCallLabel(evidence);
  const calls = `${recorded} ${recorded === 1 ? "erfasster Tool-Aufruf" : "erfasste Tool-Aufrufe"} zur Validierung`;
  return failed ? `${calls}, ${failed} fehlgeschlagen` : calls;
}

export function approvalText(locale: Locale, evidence: CodingApprovalEvidence): string {
  if (locale !== "de") return approvalLabel(evidence);
  const required = `${evidence.required} erforderlich`;
  if (evidence.recorded === null) return `${required} · keine Freigaben erfasst`;
  const granted = evidence.granted ?? 0;
  const rejected = evidence.rejected ?? 0;
  const open = Math.max(evidence.recorded - granted - rejected, 0);
  const unreadable = evidence.unrecognized ? `, ${evidence.unrecognized} unlesbar` : "";
  return `${required} · ${granted} erteilt, ${rejected} abgelehnt, ${open} ohne Entscheidung${unreadable}`;
}

type Pattern = readonly [RegExp, (value: string) => string];

// The next steps and outcomes the session model words with a plan version or a count in them.
const NEXT_ACTIONS: readonly Pattern[] = [
  [/^Review draft Work Plan v(\S+)$/, (version) => `Entwurf des Änderungsplans v${version} prüfen`],
  [/^Review Work Plan v(\S+)$/, (version) => `Änderungsplan v${version} prüfen`],
  [/^Answer the open questions on Work Plan v(\S+)$/, (version) => `Offene Fragen zum Änderungsplan v${version} beantworten`],
  [/^Create a new Work Plan version for the clarification on v(\S+)$/,
    (version) => `Neue Version des Änderungsplans für die Klärung zu v${version} erstellen`],
  [/^Create a new Work Plan version \(v(\S+) was rejected\)$/,
    (version) => `Neue Version des Änderungsplans erstellen (v${version} wurde abgelehnt)`],
  [/^Create a new Work Plan version$/, () => "Neue Version des Änderungsplans erstellen"],
];
const OUTCOME_PARTS: readonly Pattern[] = [
  [/^Completed$/, () => "Abgeschlossen"],
  [/^Cancelled$/, () => "Abgebrochen"],
  [/^plan v(\S+)$/, (version) => `Plan v${version}`],
  [/^(\d+) pull requests?$/, (count) => `${count} Pull Request${count === "1" ? "" : "s"}`],
  [/^changes recorded, no pull request$/, () => "Änderungen erfasst, kein Pull Request"],
  [/^no code change$/, () => "keine Codeänderung"],
];

function matched(patterns: readonly Pattern[], english: string): string | null {
  for (const [pattern, german] of patterns) {
    const match = english.match(pattern);
    if (match) return german(match[1] ?? "");
  }
  return null;
}

/** The session's next step or outcome (`session.nextAction`) in the shown language. */
export function nextActionText(locale: Locale, english: string): string {
  if (locale !== "de") return english;
  const ended = english.match(/^(Completed|Cancelled)\. No change was made in this session\.$/);
  if (ended) return `${ended[1] === "Completed" ? "Abgeschlossen" : "Abgebrochen"}. In dieser Sitzung wurde nichts geändert.`;
  const action = matched(NEXT_ACTIONS, english);
  if (action) return action;
  const parts = english.split(" · ").map((part) => matched(OUTCOME_PARTS, part));
  return parts.every((part) => part !== null) ? parts.join(" · ") : sessionsText(locale, english);
}
