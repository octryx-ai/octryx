import { useEffect, useRef } from "react";

import type { ThreadSummary } from "../chatThreadTypes";
import { text, useLocale } from "../i18n/index";
import { PinIcon } from "./ChatShellIcons";
import { ThreadStatusIcon } from "./ThreadStatusIcon";
import { threadSignalLabel } from "./threadSignalKind";
import { threadStatusLabel, type ThreadStatusKind } from "./threadStatusText";
import { LaptopIcon } from "./threadSidebarIcons";
import { threadRowTime } from "./threadTime";

/** The status icon of a row: its own shape, a colour and an accessible name for every status. */
export function ThreadMarker({ kind, stopReason }: { kind: ThreadStatusKind; stopReason?: string | null }) {
  const locale = useLocale();
  return (
    <span
      className={`thread-status thread-status--${kind}`}
      role="img"
      aria-label={threadSignalLabel(kind, stopReason, locale) ?? threadStatusLabel(kind, locale)}
    >
      <ThreadStatusIcon kind={kind} />
    </span>
  );
}

/** The device a thread runs on; the row's variant carries its own accessible label. */
export function ThreadDeviceBadge({ deviceName, full = false }: { deviceName: string; full?: boolean }) {
  const locale = useLocale();
  if (full) {
    return (
      <span className="thread-card__device">
        <LaptopIcon />
        <span>{deviceName}</span>
      </span>
    );
  }
  return (
    <span
      className="thread-card__device thread-card__device--icon"
      role="img"
      aria-label={text(locale, `Runs on device ${deviceName}`, `Läuft auf Gerät ${deviceName}`)}
    >
      <LaptopIcon />
      <span>{deviceName}</span>
    </span>
  );
}

export function ThreadRowTime({ thread }: { thread: ThreadSummary }) {
  const locale = useLocale();
  const time = threadRowTime(thread.lastActivityAt ?? thread.startedAt, new Date(), locale);
  return time ? (
    <time className="thread-card__time" dateTime={time.iso} title={time.full}>{time.label}</time>
  ) : null;
}

/** Pin and last-activity time after the title. */
export function ThreadRowMeta({ thread }: { thread: ThreadSummary }) {
  const locale = useLocale();
  return (
    <span className="thread-card__meta">
      {thread.isPinned ? (
        <span className="thread-card__pin" aria-label={text(locale, "Pinned", "Angeheftet")} role="img">
          <PinIcon />
        </span>
      ) : null}
      <ThreadRowTime thread={thread} />
    </span>
  );
}

/** Rename in place (F2 or the row menu): Enter or leaving the field saves, Esc cancels (null). */
export function ThreadRenameInput({ title, onDone }: { title: string; onDone: (title: string | null) => void }) {
  const locale = useLocale();
  const inputRef = useRef<HTMLInputElement>(null);
  const settled = useRef(false);

  useEffect(() => {
    inputRef.current?.focus();
    inputRef.current?.select();
  }, []);

  const finish = (value: string | null) => {
    if (settled.current) {
      return;
    }
    settled.current = true;
    onDone(value);
  };

  return (
    <input
      ref={inputRef}
      className="thread-card__rename"
      defaultValue={title}
      maxLength={120}
      aria-label={text(locale, "Chat title", "Chattitel")}
      onKeyDown={(event) => {
        if (event.key === "Enter") {
          event.preventDefault();
          finish(event.currentTarget.value);
        } else if (event.key === "Escape") {
          event.preventDefault();
          event.stopPropagation();
          finish(null);
        }
      }}
      onBlur={(event) => finish(event.currentTarget.value)}
    />
  );
}
