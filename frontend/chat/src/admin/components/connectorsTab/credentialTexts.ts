import { text as t, type Locale } from "../../../i18n/index";

// Sentences around a credential field's label, shared by the Atlassian and source sign-in. English writes the
// label in lower case inside a sentence; German keeps it as it is and needs no article for it.

export function missingValueText(label: string, locale: Locale = "en"): string {
  return t(locale, `Enter the ${label.toLowerCase()}.`, `Füllen Sie das Feld „${label}“ aus.`);
}

export function newSecretText(label: string, locale: Locale = "en"): string {
  return t(locale, `Enter a new ${label.toLowerCase()}: the sign-in method changes, so the stored secret is not reused.`,
    `Füllen Sie das Feld „${label}“ neu aus: Die Anmeldemethode ändert sich, das gespeicherte Secret wird nicht wiederverwendet.`);
}

export function secretPlaceholder(label: string, stored: boolean, locale: Locale = "en"): string {
  return stored ? storedSecretPlaceholder(locale) : t(locale, `Enter the ${label.toLowerCase()}`, `${label} eingeben`);
}

export function storedSecretPlaceholder(locale: Locale = "en"): string {
  return t(locale, "••••••• (stored — leave blank to keep)", "••••••• (gespeichert – zum Beibehalten leer lassen)");
}
