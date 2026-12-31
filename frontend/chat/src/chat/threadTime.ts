// Last-activity time of a chat row and its time section (WP chat sidebar).
// Sections: Today / Yesterday / Previous 7 days / Earlier, by local calendar day.

import { text, type Locale } from "../i18n/index";

/** Section keys; `threadSectionText` gives the shown name. */
export const THREAD_TIME_SECTIONS = ["Today", "Yesterday", "Previous 7 days", "Earlier"] as const;

export type ThreadTimeSection = (typeof THREAD_TIME_SECTIONS)[number];

const GERMAN_SECTIONS: Record<"Pinned" | ThreadTimeSection, string> = {
  Pinned: "Angeheftet", Today: "Heute", Yesterday: "Gestern", "Previous 7 days": "Letzte 7 Tage", Earlier: "Früher",
};
const LANGUAGE_TAGS: Record<Locale, string> = { en: "en-GB", de: "de-DE" };

export function threadSectionText(label: "Pinned" | ThreadTimeSection, locale: Locale): string {
  return text(locale, label, GERMAN_SECTIONS[label]);
}

const DAY_MS = 24 * 60 * 60 * 1000;

function startOfDay(date: Date) {
  const start = new Date(date);
  start.setHours(0, 0, 0, 0);
  return start.getTime();
}

function parse(value: string | null | undefined): Date | null {
  if (!value) {
    return null;
  }
  // Server timestamps are UTC; a value without a zone is read as UTC, not local time.
  const normalized = /[zZ]|[+-]\d\d:?\d\d$/.test(value) ? value : `${value}Z`;
  const date = new Date(normalized);
  return Number.isNaN(date.getTime()) ? null : date;
}

export function threadTimeSection(value: string | null | undefined, now: Date = new Date()): ThreadTimeSection {
  const date = parse(value);
  if (!date) {
    return "Earlier";
  }
  const today = startOfDay(now);
  const at = date.getTime();
  if (at >= today) {
    return "Today";
  }
  if (at >= today - DAY_MS) {
    return "Yesterday";
  }
  if (at >= today - 7 * DAY_MS) {
    return "Previous 7 days";
  }
  return "Earlier";
}

/** `15:28`, `Yesterday`, `Tue`, `30 Sept` — the short form next to the title. */
export function threadTimeLabel(value: string | null | undefined, now: Date = new Date(), locale: Locale = "en"): string {
  const date = parse(value);
  if (!date) {
    return "";
  }
  const tag = LANGUAGE_TAGS[locale];
  const section = threadTimeSection(value, now);
  if (section === "Today") {
    return date.toLocaleTimeString(tag, { hour: "2-digit", minute: "2-digit" });
  }
  if (section === "Yesterday") {
    return threadSectionText(section, locale);
  }
  if (section === "Previous 7 days") {
    return date.toLocaleDateString(tag, { weekday: "short" });
  }
  return date.toLocaleDateString(tag, { day: "numeric", month: "short" });
}

/** The row's time, clear without its section label: `15:28`, `Tue 14:05`, `30 Sept`, `30 Sept 2025`. */
export function threadRowTime(value: string | null | undefined, now: Date = new Date(), locale: Locale = "en") {
  const date = parse(value);
  if (!date) {
    return null;
  }
  const tag = LANGUAGE_TAGS[locale];
  const section = threadTimeSection(value, now);
  const clock = date.toLocaleTimeString(tag, { hour: "2-digit", minute: "2-digit" });
  let label = clock;
  if (section === "Earlier") {
    label = threadTimeLabel(value, now, locale);
    if (date.getFullYear() !== now.getFullYear()) {
      label = `${label} ${date.getFullYear()}`;
    }
  } else if (section !== "Today") {
    label = `${date.toLocaleDateString(tag, { weekday: "short" })} ${clock}`;
  }
  return { label, iso: date.toISOString(), full: date.toLocaleString(tag, { dateStyle: "full", timeStyle: "short" }) };
}

export type ThreadSection<T> = { label: "Pinned" | ThreadTimeSection; threads: T[] };

/** Pinned first, then the time sections, each newest first; empty sections are left out. */
export function sectionThreads<T extends { isPinned?: boolean; lastActivityAt?: string | null; startedAt?: string | null }>(
  threads: T[],
  now: Date = new Date(),
): ThreadSection<T>[] {
  const activeAt = (thread: T) => parse(thread.lastActivityAt ?? thread.startedAt)?.getTime() ?? 0;
  const recent = [...threads].sort((a, b) => activeAt(b) - activeAt(a));
  const pinned = recent.filter((thread) => thread.isPinned);
  const buckets = new Map<ThreadTimeSection, T[]>(THREAD_TIME_SECTIONS.map((label) => [label, []]));
  for (const thread of recent) {
    if (!thread.isPinned) {
      buckets.get(threadTimeSection(thread.lastActivityAt ?? thread.startedAt, now))?.push(thread);
    }
  }
  const sections: ThreadSection<T>[] = pinned.length ? [{ label: "Pinned", threads: pinned }] : [];
  for (const label of THREAD_TIME_SECTIONS) {
    const bucket = buckets.get(label) ?? [];
    if (bucket.length) {
      sections.push({ label, threads: bucket });
    }
  }
  return sections;
}
