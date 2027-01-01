import { formatLocaleDate, localTimeZone, text } from "../../../i18n/index";
import type { Locale } from "../../../i18n/index";
import type { MemoryItem } from "./memoryApi";

// Kept in both languages until it is shown, so a notice on screen follows a language change.
export type Phrase = { en: string; de: string };

export const phraseText = (locale: Locale, phrase: Phrase) => text(locale, phrase.en, phrase.de);

const STATES: Record<string, Phrase> = {
  confirmed: { en: "Confirmed", de: "Bestätigt" },
  observed: { en: "Unconfirmed", de: "Unbestätigt" },
  contradicted: { en: "Contradicted", de: "Widersprochen" },
  promoted: { en: "Promoted", de: "Übernommen" },
  superseded: { en: "Superseded", de: "Ersetzt" },
  expired: { en: "Expired", de: "Abgelaufen" },
  forgotten: { en: "Forgotten", de: "Vergessen" },
};
const AUTHORS: Record<string, Phrase> = {
  human_stated: { en: "stated by a person", de: "von einer Person angegeben" },
  model_inferred: { en: "inferred by the agent", de: "vom Agenten abgeleitet" },
  verified: { en: "verified against evidence", de: "anhand von Belegen geprüft" },
};
const SCOPES: Record<string, Phrase> = {
  personal: { en: "Personal", de: "Persönlich" },
  workspace: { en: "Workspace", de: "Workspace" },
};
const CLASSES: Record<string, Phrase> = {
  personal: { en: "Personal", de: "Persönlich" },
  decision: { en: "Decision", de: "Entscheidung" },
  convention: { en: "Convention", de: "Konvention" },
  learning: { en: "Learning", de: "Erkenntnis" },
  episode_summary: { en: "Session summary", de: "Sitzungszusammenfassung" },
  answer_feedback: { en: "Answer feedback", de: "Antwort-Feedback" },
};

// A value this page does not know is an identifier: it is shown as it is, never guessed.
function labelIn(catalog: Record<string, Phrase>) {
  return (locale: Locale, value: string) => (catalog[value] ? phraseText(locale, catalog[value]) : value);
}

export const stateLabel = labelIn(STATES);
export const authorLabel = labelIn(AUTHORS);
export const scopeLabel = labelIn(SCOPES);
export const classLabel = labelIn(CLASSES);

/** Where a memory comes from; a memory is never presented as a cited source. */
export function originText(locale: Locale, item: MemoryItem): string {
  const day = formatLocaleDate(locale, item.created_at, localTimeZone(), "");
  if (item.session_id || item.session_link) {
    return day ? text(locale, `From session of ${day}`, `Aus Sitzung vom ${day}`) : text(locale, "From a session", "Aus einer Sitzung");
  }
  return day ? text(locale, `Recorded on ${day}`, `Erfasst am ${day}`)
    : text(locale, "Origin session not documented", "Ursprungssitzung nicht dokumentiert");
}

export const MEMORY_NOTICES = {
  corrected: { en: "Corrected. The old wording is superseded and no longer recalled.",
    de: "Korrigiert. Der alte Wortlaut ist ersetzt und wird nicht mehr abgerufen." },
  forgotten: { en: "Forgotten. The text and its earlier versions are erased.",
    de: "Vergessen. Der Text und seine früheren Versionen sind gelöscht." },
  confirmed: { en: "Confirmed.", de: "Bestätigt." },
  captureOn: { en: "Automatic capture is on.", de: "Die automatische Erfassung ist eingeschaltet." },
  captureOff: { en: "Automatic capture is off.", de: "Die automatische Erfassung ist ausgeschaltet." },
} satisfies Record<string, Phrase>;

/** The server's reason stays as it was sent; only the sentence around it is translated. */
export function failurePhrase(reason: string, saved: boolean): Phrase {
  return saved ? { en: `Saved, but the list could not be reloaded: ${reason}`,
    de: `Gespeichert, aber die Liste konnte nicht neu geladen werden: ${reason}` } : { en: reason, de: reason };
}
