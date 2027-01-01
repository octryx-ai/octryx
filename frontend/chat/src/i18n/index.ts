import type { Locale } from "./localeStore";

export type { Locale } from "./localeStore";
export {
  DEFAULT_LOCALE,
  LOCALE_STORAGE_KEY,
  getLocale,
  initLocale,
  isLocale,
  setLocale,
  subscribeLocale,
  useLocale,
} from "./localeStore";
export {
  formatLocaleClock,
  formatLocaleDate,
  formatLocaleDateTime,
  formatLocaleExactTime,
  formatLocaleNumber,
  localTimeZone,
} from "./localeFormat";

export function text(locale: Locale, english: string, german: string): string {
  return locale === "de" ? german : english;
}
