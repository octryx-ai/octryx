import { formatLocaleDateTime, formatLocaleExactTime, localTimeZone, useLocale } from "../../i18n/index";
import { TimeText } from "../../features/format/TimeText";
import { timeOf } from "../../features/format/dateTime";

// When a run started. German shows the date and time in every mode, with the exact time as tooltip.
export function WorkRunsTime({ value, mode, fallback = "–" }: {
  value: string | null | undefined;
  mode?: "relative" | "dateTime";
  fallback?: string;
}) {
  const locale = useLocale();
  const time = timeOf(value);
  if (locale !== "de" || time === null) return <TimeText value={value} mode={mode} fallback={fallback} />;
  const zone = localTimeZone();
  return (
    <time dateTime={new Date(time).toISOString()} title={formatLocaleExactTime(locale, time, zone)}>
      {formatLocaleDateTime(locale, time, zone, fallback)}
    </time>
  );
}
