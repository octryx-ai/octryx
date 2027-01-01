// A moment on the Flows page. German shows the date and time, with the exact time as tooltip.
import { TimeText } from "../../../features/format/TimeText";
import { formatLocaleDateTime, formatLocaleExactTime, localTimeZone, useLocale } from "../../../i18n/index";

export function FlowTime({ value }: { value: string }) {
  const locale = useLocale();
  if (locale === "en") return <TimeText value={value} />;
  const zone = localTimeZone();
  return <time dateTime={value} title={formatLocaleExactTime(locale, value, zone)}>{formatLocaleDateTime(locale, value, zone)}</time>;
}
