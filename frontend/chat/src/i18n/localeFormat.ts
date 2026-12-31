import type { Locale } from "./localeStore";
import { serverTimeOf } from "./serverTime";

type TimeInput = string | number | Date | null | undefined;

const LANGUAGE_TAGS: Record<Locale, string> = { en: "en-GB", de: "de-DE" };
const DATE: Intl.DateTimeFormatOptions = { year: "numeric", month: "short", day: "numeric" };
const CLOCK: Intl.DateTimeFormatOptions = { hour: "2-digit", minute: "2-digit", hourCycle: "h23" };

function timestampOf(value: TimeInput): number | null {
  const time = value instanceof Date ? value.getTime() : typeof value === "number" ? value : serverTimeOf(value);
  return time !== null && Number.isFinite(time) ? time : null;
}

function formatTime(
  locale: Locale, value: TimeInput, timeZone: string, options: Intl.DateTimeFormatOptions, fallback: string,
): string {
  const time = timestampOf(value);
  if (time === null) return fallback;
  try {
    return new Intl.DateTimeFormat(LANGUAGE_TAGS[locale], { ...options, timeZone }).format(time);
  } catch {
    // An unknown zone or out-of-range date shows the fallback, never a time in some other zone.
    return fallback;
  }
}

/** The IANA zone of this browser, for callers that show times where the person is. */
export function localTimeZone(): string {
  return Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC";
}

export function formatLocaleNumber(
  locale: Locale, value: number | null | undefined, options: Intl.NumberFormatOptions = {}, fallback = "—",
): string {
  if (typeof value !== "number" || !Number.isFinite(value)) return fallback;
  return new Intl.NumberFormat(LANGUAGE_TAGS[locale], options).format(value);
}

export function formatLocaleDate(locale: Locale, value: TimeInput, timeZone: string, fallback = "—"): string {
  return formatTime(locale, value, timeZone, DATE, fallback);
}

export function formatLocaleClock(locale: Locale, value: TimeInput, timeZone: string, fallback = "—"): string {
  return formatTime(locale, value, timeZone, CLOCK, fallback);
}

export function formatLocaleDateTime(locale: Locale, value: TimeInput, timeZone: string, fallback = "—"): string {
  return formatTime(locale, value, timeZone, { ...DATE, ...CLOCK }, fallback);
}

/** `7. Okt. 2026, 13:31:07 MESZ`: the exact moment, for tooltips. */
export function formatLocaleExactTime(locale: Locale, value: TimeInput, timeZone: string, fallback = ""): string {
  return formatTime(locale, value, timeZone, { ...DATE, ...CLOCK, second: "2-digit", timeZoneName: "short" }, fallback);
}
