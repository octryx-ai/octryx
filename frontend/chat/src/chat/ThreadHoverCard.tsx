import { createPortal } from "react-dom";

import { text, useLocale } from "../i18n/index";
import { ThreadDeviceBadge, ThreadMarker } from "./ThreadRowParts";
import { threadSignalLabel } from "./threadSignalKind";
import { threadStatusKind } from "./threadStatus";
import { threadStatusLabel } from "./threadStatusText";
import { ThreadFolderIcon } from "./threadSidebarIcons";
import { threadTimeLabel } from "./threadTime";
import type { ThreadHoverState } from "./useThreadHoverCard";

export function ThreadHoverCard({ hover }: { hover: ThreadHoverState | null }) {
  const locale = useLocale();
  if (!hover) {
    return null;
  }
  const { thread } = hover;
  const kind = threadStatusKind(thread);
  const time = threadTimeLabel(thread.lastActivityAt ?? thread.startedAt, new Date(), locale);
  return createPortal(
    <div className="thread-hovercard" role="tooltip" style={{ top: hover.top, left: hover.left }}>
      <strong>{thread.title}</strong>
      <div>
        <ThreadFolderIcon />
        <span>
          {hover.workspace}
          {time ? ` · ${time}` : ""}
        </span>
      </div>
      <div>
        <ThreadMarker kind={kind} stopReason={thread.latestTurnStopReason} />
        <span>{threadSignalLabel(kind, thread.latestTurnStopReason, locale) ?? threadStatusLabel(kind, locale)}</span>
      </div>
      {thread.executionTarget?.kind === "device" ? (
        <div>
          <ThreadDeviceBadge full
            deviceName={`${text(locale, "Run on", "Ausführen auf")}: ${thread.executionTarget.deviceName}`} />
        </div>
      ) : null}
      {thread.executionTarget?.modelRequested ? (
        <div>
          <span>
            {text(locale, `Runs on ${thread.executionTarget.model} instead of ${thread.executionTarget.modelRequested}`,
              `Läuft mit ${thread.executionTarget.model} statt ${thread.executionTarget.modelRequested}`)}
          </span>
        </div>
      ) : null}
    </div>,
    document.body,
  );
}
