import { providerKnowledge } from "../../../../features/providers/installedKnowledge";
// The short words of Knowledge › Sources in English and German: states, outcomes, nouns, intervals and times.
import { formatRelative } from "../../../../features/format/dateTime";
import { itemNoun } from "../../../../features/workspaceKnowledge/connectorFreshness";
import { intervalText } from "../../../../features/workspaceKnowledge/connectorDisplay";
import { ACCESS_MODE_LABEL } from "../../../../features/workspaceKnowledge/connectorTypes";
import type { AccessMode, OutcomeKind, RunState } from "../../../../features/workspaceKnowledge/connectorTypes";
import { sourceOriginLabel } from "../../../../features/workspaceKnowledge/sources/sourceState";
import type { SourceStateWord } from "../../../../features/workspaceKnowledge/sources/sourceState";
import { formatLocaleClock, formatLocaleDateTime, localTimeZone, text } from "../../../../i18n/index";
import type { Locale } from "../../../../i18n/index";

const STATE_DE: Record<SourceStateWord, string> = {
  Syncing: "Wird synchronisiert", "Up to date": "Aktuell", Synced: "Synchronisiert", "Out of date": "Veraltet",
  "Needs attention": "Handlungsbedarf", Paused: "Pausiert", "Never synced": "Nie synchronisiert",
};
const RUN_STATE: Record<RunState, [string, string]> = {
  completed: ["completed", "abgeschlossen"],
  budget_exhausted: ["more to sync", "noch nicht vollständig"],
  needs_configuration: ["needs configuration", "Konfiguration nötig"],
  running: ["running", "läuft"],
  failed: ["failed", "fehlgeschlagen"],
};
const OUTCOME_DE: Record<OutcomeKind, string> = {
  created: "erstellt", updated: "aktualisiert", unchanged: "unverändert", retired: "entfernt", skipped: "übersprungen",
  failed: "fehlgeschlagen", deferred: "zurückgestellt",
};
const ACCESS_MODE_DE: Record<AccessMode, string> = { read_only: "Nur lesen", read_write: "Lesen und schreiben" };
const ORIGIN_DE: Record<string, string> = {
  upload: "Hochgeladene Dokumente", custom_rest: "REST-API",
};
const NOUN_DE: Record<string, [string, string]> = {
  ...Object.fromEntries(providerKnowledge.map((item) => [item.kind, item.nounsDe])),
};

export const stateLabel = (locale: Locale, word: SourceStateWord) => text(locale, word, STATE_DE[word]);
export const accessModeLabel = (locale: Locale, mode: AccessMode) => text(locale, ACCESS_MODE_LABEL[mode], ACCESS_MODE_DE[mode]);

/** A state or outcome this UI does not know yet is shown as the server sent it. */
export function runStateLabel(locale: Locale, state: RunState): string {
  const words = RUN_STATE[state];
  return words ? text(locale, words[0], words[1]) : state;
}
export const outcomeLabel = (locale: Locale, outcome: OutcomeKind) => text(locale, outcome, OUTCOME_DE[outcome] ?? outcome);

export function originText(locale: Locale, kind: string): string {
  const english = sourceOriginLabel(kind);
  return text(locale, english, ORIGIN_DE[kind] ?? english);
}

export function nounText(locale: Locale, kind: string, plural: boolean): string {
  const [one, many] = NOUN_DE[kind] ?? ["Element", "Elemente"];
  return text(locale, itemNoun(kind, plural), plural ? many : one);
}

export function intervalWords(locale: Locale, minutes: number): string {
  if (locale === "en") return intervalText(minutes);
  const days = Math.floor(minutes / 1440);
  const hours = Math.floor((minutes % 1440) / 60);
  const rest = minutes % 60;
  return [days ? `${days} Tg.` : "", hours ? `${hours} Std.` : "", rest ? `${rest} Min.` : ""].filter(Boolean).join(" ") || "0 Min.";
}

export const dateTimeText = (locale: Locale, value: string | number | null | undefined) =>
  formatLocaleDateTime(locale, value, localTimeZone());
export const clockText = (locale: Locale, value: string | number | null | undefined) =>
  formatLocaleClock(locale, value, localTimeZone());

const MINUTE = 60_000;
const HOUR = 60 * MINUTE;
const DAY = 24 * HOUR;

/** "5 min ago" / "vor 5 Min."; older than a week the date and time, like every relative time of the product. */
export function relativeTimeText(locale: Locale, time: number, now = Date.now()): string {
  if (locale === "en") return formatRelative(time, "—", now);
  const span = Math.abs(now - time);
  const prefix = time > now ? "in" : "vor";
  if (span < MINUTE) return time > now ? "in weniger als einer Minute" : "gerade eben";
  if (span < HOUR) return `${prefix} ${Math.floor(span / MINUTE)} Min.`;
  if (span < DAY) return `${prefix} ${Math.floor(span / HOUR)} Std.`;
  if (time <= now && span < 7 * DAY) {
    const days = Math.floor(span / DAY);
    return `vor ${days} ${days === 1 ? "Tag" : "Tagen"}`;
  }
  return dateTimeText(locale, time);
}
