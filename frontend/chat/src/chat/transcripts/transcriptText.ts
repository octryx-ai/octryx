import { formatClock, formatDateTime, timeOf } from "../../features/format/dateTime";
import { timeText } from "../../features/format/localeTime";
import { MAIN_STREAM, streamLabel, type TranscriptItem, type TranscriptStream } from "../../features/transcripts/transcriptModel";
import { formatLocaleClock, localTimeZone, text, type Locale } from "../../i18n/index";
import { formatBytes, type DisplayItem } from "./transcriptEntryItems";

// The transcript view's own words and times. Tool names, entry types and the stored lines stay as recorded.

const LABELS = new Map([
  ["You", "Sie"], ["Tool result", "Tool-Ergebnis"], ["Thinking", "Denkschritte"], ["Tool call", "Tool-Aufruf"],
  ["Message part", "Nachrichtenteil"], ["Unreadable line", "Unlesbare Zeile"], ["Entry", "Eintrag"],
  ["Line too large, not stored", "Zeile zu gross, nicht gespeichert"],
  ["Line could not be read", "Zeile konnte nicht gelesen werden"],
]);

/** A tool call is labelled with the tool's recorded name, so only its missing-name fallback is translated. */
export function blockLabel(locale: Locale, item: Pick<DisplayItem, "kind" | "label">): string {
  if (locale === "en" || (item.kind === "tool_use" && item.label !== "Tool call")) return item.label;
  return LABELS.get(item.label) ?? item.label;
}

export function blockSummary(locale: Locale, item: Pick<DisplayItem, "kind" | "summary">): string {
  return locale === "de" && item.kind === "unparsed" ? LABELS.get(item.summary) ?? item.summary : item.summary;
}

export function blockMeta(locale: Locale, item: Pick<DisplayItem, "timestamp" | "line">): string {
  const clock = !item.timestamp ? "" : locale === "en" ? formatClock(item.timestamp, "")
    : formatLocaleClock(locale, item.timestamp, localTimeZone(), "");
  return `${item.timestamp ? `${clock} · ` : ""}${text(locale, "line", "Zeile")} ${item.line}`;
}

function dateTime(locale: Locale, value: string | null | undefined): string {
  if (locale === "en") return value ? formatDateTime(value, "") : "";
  const time = timeOf(value);
  return time === null ? "" : timeText(locale, time, "dateTime");
}

export function sessionOptionLabel(locale: Locale, item: TranscriptItem): string {
  const job = item.deviceJobId ? `${text(locale, "job", "Auftrag")} ${item.deviceJobId}` : "";
  return [dateTime(locale, item.firstAt), job].filter(Boolean).join(" · ") || item.sessionId;
}

export function transcriptSubtitle(locale: Locale, item: TranscriptItem, stream: TranscriptStream | undefined): string {
  const first = dateTime(locale, item.firstAt);
  const last = dateTime(locale, item.lastAt);
  const range = first && last && first !== last ? `${first} – ${last}` : first || last;
  const lines = stream ? `${stream.lines} ${text(locale, "lines", stream.lines === 1 ? "Zeile" : "Zeilen")}` : "";
  return [range, lines, `${formatBytes(item.bytesStored)} ${text(locale, "stored", "gespeichert")}`].filter(Boolean).join(" · ");
}

export function streamTabLabel(locale: Locale, stream: string): string {
  return locale === "de" && stream === MAIN_STREAM ? "Haupt-Agent" : streamLabel(stream);
}
