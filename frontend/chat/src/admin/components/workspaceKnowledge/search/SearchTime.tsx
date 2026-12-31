import { timeOf } from "../../../../features/format/dateTime";
import { TimeText } from "../../../../features/format/TimeText";
import { formatLocaleDate, formatLocaleDateTime, localTimeZone, useLocale } from "../../../../i18n/index";

const MINUTE = 60_000;
const HOUR = 60 * MINUTE;
const DAY = 24 * HOUR;

function recentGerman(time: number, now: number): string | null {
  const age = now - time;
  if (age < 0 || age >= 7 * DAY) return null;
  if (age < MINUTE) return "gerade eben";
  const format = new Intl.RelativeTimeFormat("de-DE", { style: "short" });
  if (age < HOUR) return format.format(-Math.floor(age / MINUTE), "minute");
  if (age < DAY) return format.format(-Math.floor(age / HOUR), "hour");
  return format.format(-Math.floor(age / DAY), "day");
}

/** A date in the chosen language; `recent` reads as an age for a week. English keeps the UI's shared format. */
export function SearchTime({ value, recent = false }: { value: string | number; recent?: boolean }) {
  const locale = useLocale();
  if (locale === "en") return <TimeText value={value} mode={recent ? "recent" : "date"} />;
  const time = timeOf(value);
  if (time === null) return <span>—</span>;
  const zone = localTimeZone();
  return (
    <time dateTime={new Date(time).toISOString()} title={formatLocaleDateTime(locale, time, zone)}>
      {(recent ? recentGerman(time, Date.now()) : null) ?? formatLocaleDate(locale, time, zone)}
    </time>
  );
}
