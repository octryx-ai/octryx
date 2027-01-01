import { formatExactTime } from "../../../../features/format/dateTime";
import { serverTimeOf } from "../../../../features/format/serverTime";
import { useLocale } from "../../../../i18n/index";
import { dateTimeText, relativeTimeText } from "./sourceWords";

/** A moment as "5 min ago" / "vor 5 Min.", with the exact time as tooltip; "—" when there is none. */
export function SourceTime({ value }: { value: string | number | null | undefined }) {
  const locale = useLocale();
  const time = typeof value === "number" ? value : serverTimeOf(value);
  if (time === null) return <span>—</span>;
  return (
    <time dateTime={new Date(time).toISOString()} title={locale === "en" ? formatExactTime(time) : dateTimeText(locale, time)}>
      {relativeTimeText(locale, time)}
    </time>
  );
}
