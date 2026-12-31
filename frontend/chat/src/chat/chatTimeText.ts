import { formatChatDateTime, formatChatShortDateTime, formatChatTime, parseChatTimestamp } from "../features/format/chatTimestamp";
import { exactTimeText, timeText } from "../features/format/localeTime";
import { formatLocaleClock, localTimeZone, type Locale } from "../i18n/index";

// Chat times in the chosen language. English is always chatTimestamp.ts itself, so it cannot drift.

type ChatTime = string | null | undefined;

export function chatClockText(locale: Locale, value: ChatTime, fallback = ""): string {
  if (locale === "en") return formatChatTime(value, fallback);
  return formatLocaleClock(locale, parseChatTimestamp(value), localTimeZone(), fallback);
}

export function chatDateTimeText(locale: Locale, value: ChatTime, fallback = ""): string {
  if (locale === "en") return formatChatShortDateTime(value, fallback);
  const date = parseChatTimestamp(value);
  return date ? timeText(locale, date.getTime(), "dateTime") : fallback;
}

export function chatExactTimeText(locale: Locale, value: ChatTime, fallback = "—"): string {
  if (locale === "en") return formatChatDateTime(value, fallback);
  return exactTimeText(locale, parseChatTimestamp(value)) || fallback;
}
