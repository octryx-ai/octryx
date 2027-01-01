import { text as t, type Locale } from "../../i18n/index";

const VALID = /^([1-9][0-9]{0,4})([hd])$/;

export function validityError(text: string, locale: Locale = "en"): string {
  const match = VALID.exec(text.trim().toLowerCase());
  if (!match) {
    return t(locale, "Enter hours or days, for example 12h, 1d or 90d.", "Geben Sie Stunden oder Tage ein, zum Beispiel 12h, 1d oder 90d.");
  }
  const hours = Number(match[1]) * (match[2] === "d" ? 24 : 1);
  if (hours < 1 || hours > 365 * 24) return t(locale, "Between 1h and 365d.", "Zwischen 1h und 365d.");
  return "";
}

/** "90d" in words for German; English keeps the stored short form. */
export function validityLabel(value: string, locale: Locale = "en"): string {
  const match = VALID.exec(value.trim().toLowerCase());
  if (locale !== "de" || !match) return value;
  const one = match[1] === "1";
  return `${match[1]} ${match[2] === "d" ? (one ? "Tag" : "Tage") : (one ? "Stunde" : "Stunden")}`;
}
