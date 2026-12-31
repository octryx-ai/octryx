// The confirm dialog of a bulk Archive or Delete: the breakdown per Workspace, the notes that matter and the buttons.
import { useEffect, useRef, type KeyboardEvent, type RefObject } from "react";

import { useLocale } from "../i18n/index";
import type { ThreadBulkResult } from "./threadBulkActions";
import { bulkDialogText, bulkNoteText } from "./threadBulkText";
import type { ThreadBulkDialog } from "./threadBulkTypes";
import { InfoIcon, UndoIcon, WarnIcon } from "./threadSidebarIcons";
import type { ThreadBulkController } from "./useThreadBulk";

function Note({ tone, icon, children }: { tone?: "warn" | "danger"; icon: React.ReactNode; children: React.ReactNode }) {
  return (
    <div className={`thread-bulk-dialog__note ${tone ? `thread-bulk-dialog__note--${tone}` : ""}`}>
      {icon}
      <span>{children}</span>
    </div>
  );
}

// Tab and Shift-Tab stay inside the dialog.
function trapFocus(event: KeyboardEvent<HTMLDivElement>) {
  if (event.key !== "Tab") {
    return;
  }
  const focusable = Array.from(
    event.currentTarget.querySelectorAll<HTMLButtonElement>("button:not(:disabled)"),
  );
  if (!focusable.length) {
    return;
  }
  const first = focusable[0];
  const last = focusable[focusable.length - 1];
  if (event.shiftKey && document.activeElement === first) {
    event.preventDefault();
    last.focus();
  } else if (!event.shiftKey && document.activeElement === last) {
    event.preventDefault();
    first.focus();
  }
}

function PreviewNotes({ dialog, preview, isDelete }: { dialog: ThreadBulkDialog; preview: ThreadBulkResult; isDelete: boolean }) {
  const notes = bulkNoteText(isDelete, useLocale());
  return (
    <>
      {dialog.notLoaded ? <Note icon={<InfoIcon />}>{notes.notLoaded(dialog.notLoaded)}</Note> : null}
      {preview.subChats ? <Note icon={<InfoIcon />}>{notes.subChats(preview.subChats)}</Note> : null}
      {preview.running ? <Note tone="warn" icon={<WarnIcon />}>{notes.running(preview.running)}</Note> : null}
      <Note tone={isDelete ? "danger" : undefined} icon={isDelete ? <WarnIcon /> : <UndoIcon />}>{notes.outcome}</Note>
    </>
  );
}

function DialogBody({ dialog, isDelete, total }: { dialog: ThreadBulkDialog; isDelete: boolean; total: number }) {
  const words = bulkDialogText(isDelete, useLocale());
  const preview = dialog.preview;
  return (
    <div className="thread-bulk-dialog__body" id="thread-bulk-dialog-body">
      {preview ? (
        <>
          <div className="thread-bulk-dialog__breakdown">
            {preview.byProject.map((row) => (
              <div key={row.projectId || "none"}>
                <span>{row.projectName}</span>
                <span>{row.count}</span>
              </div>
            ))}
            <div>
              <span>{words.total}</span>
              <span>{total}</span>
            </div>
          </div>
          <PreviewNotes dialog={dialog} preview={preview} isDelete={isDelete} />
        </>
      ) : dialog.error !== null ? null : (
        <p className="thread-bulk-dialog__pending">{words.checking}</p>
      )}
      {dialog.error !== null ? (
        <Note tone="danger" icon={<WarnIcon />}>
          {dialog.error || (preview ? words.actionFailed : words.checkFailed)}
        </Note>
      ) : null}
    </div>
  );
}

function DialogFooter({ threadBulk, dialog, affected, isDelete, cancelRef, confirmRef }: {
  threadBulk: ThreadBulkController;
  dialog: ThreadBulkDialog;
  affected: number;
  isDelete: boolean;
  cancelRef: RefObject<HTMLButtonElement>;
  confirmRef: RefObject<HTMLButtonElement>;
}) {
  const words = bulkDialogText(isDelete, useLocale());
  return (
    <footer>
      <button
        ref={cancelRef}
        type="button"
        className="admin-panel__action-btn"
        disabled={dialog.running}
        onClick={threadBulk.closeDialog}
      >
        {words.cancel}
      </button>
      <button
        ref={confirmRef}
        type="button"
        className={`admin-panel__action-btn ${isDelete ? "admin-panel__action-btn--danger-solid" : "admin-panel__action-btn--primary"}`}
        disabled={!dialog.preview || !affected || dialog.running}
        onClick={() => void threadBulk.confirmDialog()}
      >
        {dialog.running ? words.running : words.confirm(affected)}
      </button>
    </footer>
  );
}

export function ThreadBulkDialogView({ threadBulk }: { threadBulk: ThreadBulkController }) {
  const locale = useLocale();
  const dialog = threadBulk.dialog;
  const cancelRef = useRef<HTMLButtonElement>(null);
  const confirmRef = useRef<HTMLButtonElement>(null);
  const isDelete = dialog?.action === "delete";
  const ready = Boolean(dialog?.preview);

  useEffect(() => {
    // Delete starts on the safe button; Archive on the confirm button once the numbers are in.
    (isDelete || !ready ? cancelRef : confirmRef).current?.focus();
  }, [isDelete, ready]);

  if (!dialog) {
    return null;
  }
  const preview = dialog.preview;
  const total = preview ? preview.byProject.reduce((sum, row) => sum + row.count, 0) : 0;
  const affected = preview?.affectedIds.length ?? 0;
  return (
    <div
      className="thread-bulk-dialog__backdrop"
      onClick={(event) => {
        if (event.target === event.currentTarget && !dialog.running) {
          threadBulk.closeDialog();
        }
      }}
    >
      <div
        className="thread-bulk-dialog"
        role="alertdialog"
        aria-modal="true"
        aria-labelledby="thread-bulk-dialog-title"
        aria-describedby="thread-bulk-dialog-body"
        onKeyDown={trapFocus}
      >
        <header>
          <h2 id="thread-bulk-dialog-title">
            {bulkDialogText(isDelete, locale).title(preview ? total : null)}
          </h2>
        </header>
        <DialogBody dialog={dialog} isDelete={isDelete} total={total} />
        <DialogFooter threadBulk={threadBulk} dialog={dialog} affected={affected} isDelete={isDelete}
          cancelRef={cancelRef} confirmRef={confirmRef} />
      </div>
    </div>
  );
}
