import { text, type Locale } from "../../../i18n/index";

// German for the labels of voiceContract.ts, by their English text. Product and voice names stay as they are.
const GERMAN: Record<string, string> = {
  Quality: "Qualität",
  Model: "Modell",
  Region: "Region",
  "High definition": "Hohe Auflösung",
  "API key": "API-Schlüssel",
  "API key (optional)": "API-Schlüssel (optional)",
  "Access key ID": "Zugriffsschlüssel-ID",
  "Secret access key": "Geheimer Zugriffsschlüssel",
  "Server address": "Serveradresse",
  "Subscription key": "Abonnementschlüssel",
  "Whisper (self-hosted)": "Whisper (selbst betrieben)",
  "Detect automatically": "Automatisch erkennen",
  English: "Englisch",
  German: "Deutsch",
  French: "Französisch",
  Italian: "Italienisch",
};

export const voiceLabel = (locale: Locale, english: string): string => text(locale, english, GERMAN[english] ?? english);

/** A field's label, marked when its secret is already stored. */
export const secretLabel = (locale: Locale, english: string, stored: boolean): string =>
  `${voiceLabel(locale, english)}${stored ? text(locale, " (stored ✓)", " (gespeichert ✓)") : ""}`;
