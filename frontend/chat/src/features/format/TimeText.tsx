import { useLocale } from "../../i18n/index";
import { timeOf } from "./dateTime";
import { exactTimeText, timeText, type TimeMode } from "./localeTime";

type TimeTextProps = {
  value: string | number | Date | null | undefined;
  // relative: "11 min ago" (default); dateTime: "13:31"; date: "".
  // recent: relative up to 7 days, then the date (list columns such as "Updated").
  mode?: TimeMode;
  fallback?: string;
  className?: string;
};

/** A moment in the UI's one format and the chosen language, with the exact time as tooltip. */
export function TimeText({ value, mode = "relative", fallback = "—", className }: TimeTextProps) {
  const locale = useLocale();
  const time = timeOf(value);
  if (time === null) return <span className={className}>{fallback}</span>;
  return (
    <time className={className} dateTime={new Date(time).toISOString()} title={exactTimeText(locale, time)}>
      {timeText(locale, time, mode)}
    </time>
  );
}
