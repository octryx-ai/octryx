// German words for the Teams target description. The parser keeps its English labels and the target's own values.
import { text, type Locale } from "../../i18n/index";

const GERMAN_TARGET_WORDS: Record<string, string> = {
  "Existing conversation": "Bestehende Unterhaltung",
  "New channel thread per delivery": "Neuer Kanal-Thread pro Zustellung",
  "Service URL": "Dienst-URL",
  "Tenant ID": "Mandanten-ID",
  "Team ID": "Team-ID",
  "Channel ID": "Kanal-ID",
  "Conversation ID": "Unterhaltungs-ID",
  "A new channel thread needs five parts: thread|serviceUrl|tenantId|teamId|channelId.":
    "Ein neuer Kanal-Thread benötigt fünf Teile: thread|serviceUrl|tenantId|teamId|channelId.",
  "An existing conversation needs two parts: serviceUrl|conversationId.":
    "Eine bestehende Unterhaltung benötigt zwei Teile: serviceUrl|conversationId.",
};

/** A kind, part label or message of the target parser; words without a German entry stay as they are. */
export function channelTargetText(locale: Locale, english: string): string {
  return text(locale, english, Object.hasOwn(GERMAN_TARGET_WORDS, english) ? GERMAN_TARGET_WORDS[english] : english);
}
