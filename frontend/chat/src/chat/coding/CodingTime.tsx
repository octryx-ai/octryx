import { TimeText } from "../../features/format/TimeText";
import { timeOf } from "../../features/format/dateTime";
import { formatLocaleDateTime, localTimeZone, useLocale } from "../../i18n/index";

type CodingTimeProps = { value: string | null | undefined; fallback?: string; className?: string };

/** A moment of a coding session: the UI's shared format in English, the date and time in German. */
export function CodingTime({ value, fallback, className }: CodingTimeProps) {
  const locale = useLocale();
  const time = timeOf(value);
  if (locale === "en" || time === null) return <TimeText value={value} fallback={fallback} className={className} />;
  const shown = formatLocaleDateTime(locale, time, localTimeZone());
  return <time className={className} dateTime={new Date(time).toISOString()} title={shown}>{shown}</time>;
}
