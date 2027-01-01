import { validationOutcome } from "./codingEvidenceModel";
import type { CodingReviewSummary, CodingSessionSummary, CodingValidationEvidence } from "./codingTypes";

// German for the facts in a session card's tooltip. Each function mirrors its English owner case by case:
// blockerCountText and reviewSummaryLabel (codingReviewSummary), validationLabel (codingEvidenceModel).

const counted = (count: number, one: string, many: string) => `${count} ${count === 1 ? one : many}`;

// An unavailable review may hide a blocker, so the count then reads as "known" only.
function blockersGerman(count: number, review: CodingReviewSummary): string {
  return review.status === "unavailable"
    ? `${counted(count, "bekanntes Hindernis", "bekannte Hindernisse")} (Arbeitsprüfung unbekannt)`
    : counted(count, "Hindernis", "Hindernisse");
}

export function validationGerman(evidence: CodingValidationEvidence): string {
  const { results, planned } = evidence;
  const unreadable = results.unrecognized ?? 0;
  const suffix =
    (unreadable ? ` · ${counted(unreadable, "unlesbarer Eintrag", "unlesbare Einträge")}` : "") +
    (planned > 0 ? ` · ${counted(planned, "Prüfung", "Prüfungen")} geplant` : "");
  const recorded = results.recorded ?? 0;
  const recordedText = counted(recorded, "erfasstes Ergebnis", "erfasste Ergebnisse");
  const passed = results.passed ?? 0;
  const failed = results.failed ?? 0;
  switch (validationOutcome(evidence)) {
    case "not_recorded":
      return `Keine Validierungsergebnisse erfasst${suffix}`;
    case "none_recorded":
      return `0 Validierungsergebnisse erfasst${suffix}`;
    case "failed":
      return `${failed} von ${counted(recorded, "erfassten Ergebnis", "erfassten Ergebnissen")} fehlgeschlagen${suffix}`;
    case "passed":
      return `${recordedText}, alle bestanden${suffix}`;
    default: {
      const open = Math.max(recorded - passed - failed, 0);
      return `${recordedText} (${passed} bestanden, ${failed} fehlgeschlagen, ${open} ohne Ausgang)${suffix}`;
    }
  }
}

export function reviewGerman(review: CodingReviewSummary): string {
  switch (review.status) {
    case "block":
      return "Arbeitsprüfung: Änderungen angefordert oder abgelehnt";
    case "pass":
      return "Arbeitsprüfung: freigegeben (keine Aussage zur PR-Bereitschaft)";
    case "review_required":
      return "Arbeitsprüfung: unvollständig";
    case "missing":
      return "Arbeitsprüfung: keine Entscheidung erfasst";
    default:
      if (review.cause === "refreshing") return "Arbeitsprüfung: wird nach der neuen Entscheidung aktualisiert…";
      if (review.cause === "refresh_failed") {
        return "Arbeitsprüfung: nicht verfügbar, die Aktualisierung nach der neuen Entscheidung ist fehlgeschlagen";
      }
      return "Arbeitsprüfung: nicht verfügbar";
  }
}

/** The German facts of a session card, in the order of the English ones; the repository name is data. */
export function sessionCardFactsGerman(session: CodingSessionSummary): string[] {
  return [
    session.repositories[0] || "Repository noch nicht geplant",
    blockersGerman(session.blockerCount, session.review),
    counted(session.recordedEvidenceCount, "erfasster Nachweis", "erfasste Nachweise"),
    counted(session.pullRequests.length, "PR", "PRs"),
    validationGerman(session.validation),
    reviewGerman(session.review),
  ];
}
