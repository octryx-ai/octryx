import { text } from "../../i18n/index";
import type { Locale } from "../../i18n/index";
import type { Correction, CorrectionCategory, CorrectionFailure } from "./correctionsApi";

export type CorrectionDraft = { quote: string; evidenceKey: string; correction: string; category: CorrectionCategory };
export const EMPTY_DRAFT: CorrectionDraft = { quote: "", evidenceKey: "", correction: "", category: "other" };

export function correctionStateText(locale: Locale, state: Correction["state"]): string {
  return state === "confirmed" ? text(locale, "Confirmed", "Bestätigt") : text(locale, "Private draft", "Privater Entwurf");
}

export function categoryText(locale: Locale, category: CorrectionCategory): string {
  if (category === "cause") return text(locale, "Wrong cause", "Falsche Ursache");
  if (category === "value") return text(locale, "Wrong value", "Falscher Wert");
  if (category === "validity") return text(locale, "Outdated or does not apply", "Veraltet oder nicht zutreffend");
  if (category === "source") return text(locale, "Wrong source", "Falsche Quelle");
  return text(locale, "Something else", "Etwas anderes");
}

export function failureText(locale: Locale, failure: CorrectionFailure): string {
  if (failure.kind === "stale") {
    return text(locale, "This answer or its corrections changed. Reload to continue.",
      "Diese Antwort oder ihre Korrekturen haben sich geändert. Neu laden, um fortzufahren.");
  }
  if (failure.kind === "gone") {
    return text(locale, "This is no longer available: it was removed, or you no longer have access.",
      "Nicht mehr verfügbar: Der Inhalt wurde entfernt oder du hast keinen Zugriff mehr.");
  }
  return failure.detail || text(locale, "The request failed. Try again.", "Die Anfrage ist fehlgeschlagen. Versuche es erneut.");
}
