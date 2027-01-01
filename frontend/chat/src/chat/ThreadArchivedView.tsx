import { useCallback, useEffect, useRef, useState } from "react";

import type { ThreadSummary } from "../chatThreadTypes";
import { readJson } from "../features/api/chatApiClient";
import { text, useLocale } from "../i18n/index";
import { ThreadChevronIcon } from "./threadSidebarIcons";
import { ThreadRowTime } from "./ThreadRowParts";
import { ThreadRowSummary } from "./ThreadRowMeta";

type ArchivedPage = { total: number; threads: ThreadSummary[]; nextOffset: number; hasMore: boolean };

const LOADING = "loading";

function appendPage(current: ArchivedPage, next: ArchivedPage): ArchivedPage {
  const shown = new Set(current.threads.map((thread) => thread.id));
  return { ...next, threads: [...current.threads, ...next.threads.filter((thread) => !shown.has(thread.id))] };
}

// Restored rows leave the server's list too, so the next page starts that many rows earlier.
function withoutRestored(current: ArchivedPage, ids: string[]): ArchivedPage {
  const threads = current.threads.filter((thread) => !ids.includes(thread.id));
  return {
    ...current,
    threads,
    total: Math.max(0, current.total - ids.length),
    nextOffset: Math.max(0, current.nextOffset - (current.threads.length - threads.length)),
  };
}

/** One request at a time: a page read while a restore runs would start at the wrong row. `busy` names the request. */
function useExclusiveRequest() {
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<{ name: string; message: string } | null>(null);
  const locked = useRef(false);
  const run = useCallback(async (name: string, request: () => Promise<void>) => {
    if (locked.current) return;
    locked.current = true;
    setBusy(name);
    setError(null);
    try {
      await request();
    } catch (requestError) {
      setError({ name, message: requestError instanceof Error ? requestError.message : "" });
    } finally {
      locked.current = false;
      setBusy(null);
    }
  }, []);
  return { busy, error, run };
}

type RestoreThreads = (ids: string[]) => Promise<{ affectedIds: string[] }>;

function useArchivedThreads(onRestore: RestoreThreads) {
  const [page, setPage] = useState<ArchivedPage | null>(null);
  const { busy, error, run } = useExclusiveRequest();

  const load = useCallback((offset: number) => run(LOADING, async () => {
    const next = await readJson<ArchivedPage>(`/chat/api/threads/archived?offset=${offset}&limit=50`);
    setPage((current) => (current && offset > 0 ? appendPage(current, next) : next));
  }), [run]);

  useEffect(() => {
    void load(0);
  }, [load]);

  const restore = (thread: ThreadSummary) => run(thread.id, async () => {
    const { affectedIds } = await onRestore([thread.id]);
    setPage((current) => (current ? withoutRestored(current, affectedIds) : current));
  });
  return { page, busy, error, load, restore };
}

function ArchivedThreadRow({ thread, busy, onRestore }: { thread: ThreadSummary; busy: string | null; onRestore: () => void }) {
  const locale = useLocale();
  return (
    <div className="thread-archived__row">
      <span className="thread-archived__text">
        <span className="thread-card__headline">
          <span className="thread-card__title-text">{thread.title}</span>
          <ThreadRowTime thread={thread} />
        </span>
        <ThreadRowSummary thread={thread} workspaceName={thread.projectName} />
      </span>
      <button
        type="button"
        className="admin-panel__action-btn"
        aria-label={text(locale, `Restore ${thread.title}`, `${thread.title} wiederherstellen`)}
        disabled={busy !== null}
        onClick={onRestore}
      >
        {busy === thread.id
          ? text(locale, "Restoring…", "Wird wiederhergestellt…")
          : text(locale, "Restore", "Wiederherstellen")}
      </button>
    </div>
  );
}

export function ThreadArchivedView({
  onBack,
  onRestore,
}: {
  onBack: () => void;
  onRestore: RestoreThreads;
}) {
  const locale = useLocale();
  const { page, busy, error, load, restore } = useArchivedThreads(onRestore);
  const title = text(locale, "Archived chats", "Archivierte Chats");
  const loadingText = text(locale, "Loading…", "Wird geladen…");
  const notShown = page ? Math.max(0, page.total - page.threads.length) : 0;
  const failure = error?.name === LOADING
    ? text(locale, "Could not load archived chats", "Archivierte Chats konnten nicht geladen werden")
    : text(locale, "Could not restore the chat", "Der Chat konnte nicht wiederhergestellt werden");

  return (
    <section className="thread-archived" aria-label={title}>
      <div className="thread-archived__head">
        <button type="button" className="icon-button sidebar__icon-btn" onClick={onBack}
          aria-label={text(locale, "Back to chats", "Zurück zu den Chats")}>
          <span className="thread-archived__back">
            <ThreadChevronIcon open={false} />
          </span>
        </button>
        <strong>{title}</strong>
        {page ? <span className="thread-group__title-meta">{page.total}</span> : null}
      </div>
      {error ? <div className="sidebar__empty" role="alert">{error.message || failure}</div> : null}
      {page && !page.threads.length && !page.hasMore ? (
        <div className="sidebar__empty">{text(locale, "No archived chats.", "Keine archivierten Chats.")}</div>
      ) : null}
      {page?.threads.map((thread) => (
        <ArchivedThreadRow key={thread.id} thread={thread} busy={busy} onRestore={() => void restore(thread)} />
      ))}
      {page?.hasMore ? (
        <button type="button" className="thread-group__load-more" disabled={busy !== null}
          onClick={() => void load(page.nextOffset)}>
          {busy === LOADING ? loadingText
            : text(locale, `Show more · ${notShown} not shown`, `Mehr anzeigen · ${notShown} nicht angezeigt`)}
        </button>
      ) : null}
    </section>
  );
}
