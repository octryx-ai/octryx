// One distinct shape per chat status, so the status never depends on colour.
import type { ThreadStatusKind } from "./threadStatusText";

const PATHS: Record<ThreadStatusKind, string> = {
  approval: "M10 2.5 16.5 5v4.5c0 3.8-2.6 6.6-6.5 8-3.9-1.4-6.5-4.2-6.5-8V5zM7 9.8l2.2 2.2L13 8",
  attention: "M3 4h14v10H9.5L6 17v-3H3zM10 6.5v3M10 11.4v.1",
  helpers: "M3 10a7 7 0 1 1 14 0a7 7 0 1 1-14 0M10 6v4l3 2",
  running: "M10 3a7 7 0 1 1-7 7",
  error: "M10 3a7 7 0 1 1 0 14 7 7 0 0 1 0-14zM7.5 7.5l5 5M12.5 7.5l-5 5",
  "turn-stopped": "M7 3h6l4 4v6l-4 4H7l-4-4V7zM7 10h6",
  stopped: "M5.5 5.5h9v9h-9z",
  done: "M4.5 10.5 8 14l7.5-8",
  idle: "M7 10h6",
};

export function ThreadStatusIcon({ kind }: { kind: ThreadStatusKind }) {
  return (
    <svg className={`thread-status__icon thread-status__icon--${kind}`} viewBox="0 0 20 20" aria-hidden="true">
      <path d={PATHS[kind]} />
    </svg>
  );
}
