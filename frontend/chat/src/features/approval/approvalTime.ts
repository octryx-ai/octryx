import type { Locale } from "../../i18n/index";
import { formatChatShortDateTime, parseChatTimestamp } from "../format/chatTimestamp";
import { timeText } from "../format/localeTime";

/** An approval's moment in the chosen language; "" when there is none. */
export function approvalTime(value: string | null | undefined, locale: Locale): string {
  if (locale === "en") return formatChatShortDateTime(value, "");
  const time = parseChatTimestamp(value);
  return time ? timeText(locale, time.getTime(), "dateTime") : "";
}
