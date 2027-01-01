// What a chat row says under its title: status, look-alike titles and the stored preview. Pure.
import type { ThreadSummary } from "../chatThreadTypes";
import { text, type Locale } from "../i18n/index";
import { threadStatusKind } from "./threadStatus";
import { threadStatusLabel, type ThreadStatusKind } from "./threadStatusText";

const MATCH_LEAD = 16;

const clean = (value: string | null | undefined) => (value ?? "").replace(/\s+/g, " ").trim();

export const threadTitleKey = (title: string) => clean(title).toLowerCase();

/** The written status; finished and idle chats show their icon only, to stay compact. */
export function threadRowStatus(thread: ThreadSummary, locale: Locale = "en"): { kind: ThreadStatusKind; label: string } | null {
  if (thread.status === "archived") {
    return null;
  }
  const kind = threadStatusKind(thread);
  return kind === "done" || kind === "idle" ? null : { kind, label: threadStatusLabel(kind, locale) };
}

export function messageCountText(thread: ThreadSummary, locale: Locale = "en"): string {
  const count = thread.messageCount;
  if (!(count > 0)) {
    return "";
  }
  return count === 1
    ? text(locale, "1 message", "1 Nachricht")
    : text(locale, `${count} messages`, `${count} Nachrichten`);
}

/** The stored preview without a repeated title, moved to the search match; else the message count. */
export function threadPreviewText(thread: ThreadSummary, query = "", locale: Locale = "en"): string {
  const title = clean(thread.title);
  let preview = clean(thread.preview);
  if (!preview || preview.toLowerCase() === title.toLowerCase()) {
    return messageCountText(thread, locale);
  }
  const stem = title.replace(/(…|\.{3})$/, "").trim();
  if (stem && stem !== title && preview.toLowerCase().startsWith(stem.toLowerCase())) {
    const rest = preview.slice(stem.length).trim();
    if (!rest) {
      return messageCountText(thread, locale);
    }
    preview = `…${rest}`;
  }
  const needle = threadTitleKey(query);
  const at = needle ? preview.toLowerCase().indexOf(needle) : -1;
  return at > MATCH_LEAD * 1.5 ? `…${preview.slice(at - MATCH_LEAD).trim()}` : preview;
}

/** Normalized titles that more than one listed chat has. */
export function lookalikeTitles(threads: ThreadSummary[]): Set<string> {
  const seen = new Set<string>();
  const repeated = new Set<string>();
  const visit = (thread: ThreadSummary) => {
    const key = threadTitleKey(thread.title);
    if (seen.has(key)) {
      repeated.add(key);
    }
    seen.add(key);
    thread.subThreads?.forEach(visit);
  };
  threads.forEach(visit);
  return repeated;
}

export function threadTreeMatches(thread: ThreadSummary, query: string): boolean {
  const needle = threadTitleKey(query);
  if (!needle) {
    return false;
  }
  return [thread.title, thread.preview].some((value) => clean(value).toLowerCase().includes(needle))
    || (thread.subThreads ?? []).some((child) => threadTreeMatches(child, query));
}
