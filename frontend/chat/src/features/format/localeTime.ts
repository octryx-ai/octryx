import { formatLocaleDate, formatLocaleDateTime, formatLocaleExactTime, localTimeZone, type Locale } from "../../i18n/index";
import { formatDate, formatDateTime, formatExactTime, formatRecent, formatRelative, timeOf } from "./dateTime";

// The shared time formats in the chosen language. English is always dateTime.ts itself, so it cannot drift.

export type TimeMode = "relative" | "dateTime" | "date" | "recent";

const MINUTE = 60_000;
const HOUR = 60 * MINUTE;
const DAY = 24 * HOUR;

/** "vor 5 Min.", "in 2 Std."; null where the shared format shows a date instead. */
function germanSpan(time: number, now: number): string | null {
  const ahead = time > now;
  const span = Math.abs(now - time);
  const prefix = ahead ? "in" : "vor";
  if (span < MINUTE) return ahead ? "in weniger als einer Minute" : "gerade eben";
  if (span < HOUR) return `${prefix} ${Math.floor(span / MINUTE)} Min.`;
  if (span < DAY) return `${prefix} ${Math.floor(span / HOUR)} Std.`;
  if (ahead || span >= 7 * DAY) return null;
  const days = Math.floor(span / DAY);
  return `vor ${days} ${days === 1 ? "Tag" : "Tagen"}`;
}

function englishTime(time: number, mode: TimeMode, now: number): string {
  if (mode === "date") return formatDate(time);
  if (mode === "dateTime") return formatDateTime(time);
  return mode === "recent" ? formatRecent(time, "—", now) : formatRelative(time, "—", now);
}

export function timeText(locale: Locale, time: number, mode: TimeMode, now: number = Date.now()): string {
  if (locale === "en") return englishTime(time, mode, now);
  const zone = localTimeZone();
  if (mode === "date") return formatLocaleDate(locale, time, zone);
  if (mode === "dateTime") return formatLocaleDateTime(locale, time, zone);
  // A recent column never mixes in a clock time: outside the last seven days it shows the date only.
  if (mode === "recent") return (time <= now ? germanSpan(time, now) : null) ?? formatLocaleDate(locale, time, zone);
  return germanSpan(time, now) ?? formatLocaleDateTime(locale, time, zone);
}

/** The exact moment with seconds and zone, for tooltips; "" when there is none. */
export function exactTimeText(locale: Locale, value: string | number | Date | null | undefined): string {
  return locale === "en" ? formatExactTime(value) : formatLocaleExactTime(locale, timeOf(value), localTimeZone());
}
