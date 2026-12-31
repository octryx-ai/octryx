import { createPortal } from "react-dom";

import type { ThreadGroup } from "../chatThreadTypes";
import { text, useLocale } from "../i18n/index";
import { ArchiveIcon, TrashIcon } from "./ChatShellIcons";
import { ThreadBulkDialogView } from "./threadBulkDialog";
import { bulkHeaderText } from "./threadBulkText";
import { hiddenSelectedCount } from "./threadSelection";
import { CloseIcon, UndoIcon } from "./threadSidebarIcons";
import type { ThreadBulkController } from "./useThreadBulk";

/** Bulk-mode replacement of the "Chats" heading: exit, live count, hint, Clear. */
export function ThreadBulkHeader({
  threadBulk,
  visibleIds,
  visibleProjectIds,
}: {
  threadBulk: ThreadBulkController;
  visibleIds: string[];
  visibleProjectIds: string[];
}) {
  const count = threadBulk.selectedCount;
  const hidden = hiddenSelectedCount(threadBulk.selection, visibleIds, visibleProjectIds);
  const locale = useLocale();
  const { title, hint } = bulkHeaderText(count, hidden, locale);
  const exitLabel = text(locale, "Exit selection (Esc)", "Auswahl beenden (Esc)");
  return (
    <div className="sidebar__bulk-head">
      <button
        type="button"
        className="icon-button sidebar__icon-btn"
        aria-label={exitLabel}
        title={exitLabel}
        onClick={threadBulk.exit}
      >
        <CloseIcon />
      </button>
      <div className="sidebar__bulk-count" aria-live="polite">
        {title}
        <small>{hint}</small>
      </div>
      {count ? (
        <button type="button" className="admin-panel__action-btn" onClick={threadBulk.clear}>
          {text(locale, "Clear", "Aufheben")}
        </button>
      ) : null}
    </div>
  );
}

/** Unloaded chats covered by the selected (search-free) scopes. */
function notLoadedCount(threadBulk: ThreadBulkController, groups: ThreadGroup[]) {
  return Object.values(threadBulk.selection.scopes).reduce((total, scope) => {
    if (scope.query) {
      return total;
    }
    const group = groups.find((candidate) => (candidate.projectId ?? "") === scope.projectId);
    return total + Math.max(0, scope.count - (group?.sessions.length ?? 0));
  }, 0);
}

export function ThreadBulkActionBar({
  threadBulk,
  groups,
}: {
  threadBulk: ThreadBulkController;
  groups: ThreadGroup[];
}) {
  const count = threadBulk.selectedCount;
  const locale = useLocale();
  const archive = text(locale, "Archive", "Archivieren");
  return (
    <div className="sidebar__bulk-bar" role="toolbar" aria-label={text(locale, "Selected chats", "Ausgewählte Chats")}>
      <button
        type="button"
        className="admin-panel__action-btn"
        disabled={!count}
        onClick={() => void threadBulk.openDialog("archive", notLoadedCount(threadBulk, groups))}
      >
        <ArchiveIcon />
        {count ? text(locale, `Archive ${count}`, `${count} archivieren`) : archive}
      </button>
      {threadBulk.canDeleteThreads ? (
        <button
          type="button"
          className="admin-panel__action-btn admin-panel__action-btn--danger"
          disabled={!count}
          onClick={() => void threadBulk.openDialog("delete", notLoadedCount(threadBulk, groups))}
        >
          <TrashIcon />
          {text(locale, "Delete", "Löschen")}
        </button>
      ) : null}
      <span className="sidebar__bulk-spacer" />
      <span className="sidebar__bulk-hint">{text(locale, "Esc to exit", "Esc beendet")}</span>
    </div>
  );
}

export function ThreadBulkOverlays({ threadBulk }: { threadBulk: ThreadBulkController }) {
  const locale = useLocale();
  const toast = threadBulk.toast;
  // Portalled: the sidebar clips its content, the dialog and the toast belong to the page.
  return createPortal(
    <>
      <ThreadBulkDialogView threadBulk={threadBulk} />
      {toast ? (
        <div className="thread-bulk-toast" role="status">
          <span>{toast.text}</span>
          {toast.undoIds.length ? (
            <>
              {/* Focus goes to Undo: the dialog that had it is gone, and Undo is the next likely step. */}
              <button
                type="button"
                className="admin-panel__action-btn"
                autoFocus
                onClick={() => void threadBulk.undo()}
              >
                <UndoIcon />
                {text(locale, "Undo", "Rückgängig")}
              </button>
              <span className="thread-bulk-toast__timer">{toast.secondsLeft}s</span>
            </>
          ) : null}
        </div>
      ) : null}
    </>,
    document.body,
  );
}
