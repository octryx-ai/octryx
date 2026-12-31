import { useLayoutEffect, useRef, useState, type KeyboardEvent, type ReactNode } from "react";
import { createPortal } from "react-dom";

import type { ThreadSummary } from "../chatThreadTypes";
import { text, useLocale } from "../i18n/index";
import {
  ArchiveIcon,
  BrainIcon,
  ExportIcon,
  PencilIcon,
  PinIcon,
  TrashIcon,
} from "./ChatShellIcons";
import { SelectChatsIcon } from "./threadSidebarIcons";

function MenuItem({
  icon,
  label,
  shortcut,
  danger = false,
  onClick,
}: {
  icon: ReactNode;
  label: string;
  shortcut?: string;
  danger?: boolean;
  onClick: () => void;
}) {
  return (
    <button
      type="button"
      role="menuitem"
      className={danger ? "thread-card__menu-danger" : undefined}
      onClick={onClick}
    >
      <span className="thread-card__menu-item-icon">{icon}</span>
      <span>{label}</span>
      {shortcut ? (
        <kbd className="thread-card__menu-kbd" aria-hidden="true">
          {shortcut}
        </kbd>
      ) : null}
    </button>
  );
}

/** Below the trigger, flipped above it near the bottom of the window; never clipped by the list. */
function useMenuPosition(anchor: HTMLElement | null) {
  const menuRef = useRef<HTMLDivElement>(null);
  const [position, setPosition] = useState<{ top: number; left: number } | null>(null);
  useLayoutEffect(() => {
    const menu = menuRef.current;
    if (!menu || !anchor) {
      return;
    }
    const rect = anchor.getBoundingClientRect();
    const height = menu.offsetHeight;
    const width = menu.offsetWidth;
    const below = rect.bottom + 4;
    const top = below + height > window.innerHeight ? rect.top - height - 4 : below;
    setPosition({
      top: Math.max(8, top),
      left: Math.max(8, Math.min(window.innerWidth - width - 8, rect.right - width + 4)),
    });
    menu.querySelector<HTMLButtonElement>("[role=menuitem]")?.focus();
  }, [anchor]);
  return { menuRef, position };
}

/** Arrows, Home and End move between the items; Esc and Tab close the menu. */
function handleMenuKeyDown(event: KeyboardEvent<HTMLDivElement>, anchor: HTMLElement | null, onClose: () => void) {
  const items = Array.from(event.currentTarget.querySelectorAll<HTMLButtonElement>("[role=menuitem]"));
  const index = items.indexOf(document.activeElement as HTMLButtonElement);
  if (event.key === "ArrowDown" || event.key === "ArrowUp") {
    event.preventDefault();
    const step = event.key === "ArrowDown" ? 1 : -1;
    items[(index + step + items.length) % items.length]?.focus();
  } else if (event.key === "Home" || event.key === "End") {
    event.preventDefault();
    items[event.key === "Home" ? 0 : items.length - 1]?.focus();
  } else if (event.key === "Escape") {
    event.preventDefault();
    event.stopPropagation();
    onClose();
    anchor?.focus();
  } else if (event.key === "Tab") {
    onClose();
  }
}

function DeleteSection({ onDelete }: { onDelete: () => void }) {
  const locale = useLocale();
  return (
    <>
      <hr />
      <MenuItem icon={<TrashIcon />} label={text(locale, "Delete…", "Löschen…")} danger onClick={onDelete} />
    </>
  );
}

/** The "…" menu of one chat row. `onSelect` is absent for sub-chats (they go with their parent). */
export function ThreadRowMenu({
  thread,
  anchor,
  canDeleteThreads,
  onClose,
  onPinToggle,
  onRename,
  onSelect,
  onArchive,
  onExport,
  onExportAnalysis,
  onDelete,
}: {
  thread: ThreadSummary;
  anchor: HTMLElement | null;
  canDeleteThreads: boolean;
  /** Esc and Tab close the menu; Esc returns the focus to the trigger. */
  onClose: () => void;
  onPinToggle: () => void;
  onRename: () => void;
  onSelect?: () => void;
  onArchive: () => void;
  onExport: () => void;
  onExportAnalysis: () => void;
  onDelete: () => void;
}) {
  const locale = useLocale();
  const { menuRef, position } = useMenuPosition(anchor);
  return createPortal(
    <div
      ref={menuRef}
      className="thread-card__menu"
      role="menu"
      aria-label={text(locale, `Actions for ${thread.title}`, `Aktionen für ${thread.title}`)}
      style={position ? { top: position.top, left: position.left } : { visibility: "hidden" }}
      onKeyDown={(event) => handleMenuKeyDown(event, anchor, onClose)}
      onClick={(event) => event.stopPropagation()}
    >
      <MenuItem icon={<PinIcon />} shortcut="P" onClick={onPinToggle}
        label={thread.isPinned ? text(locale, "Unpin", "Lösen") : text(locale, "Pin", "Anheften")} />
      <MenuItem icon={<PencilIcon />} label={text(locale, "Rename", "Umbenennen")} shortcut="F2" onClick={onRename} />
      {onSelect ? (
        <MenuItem icon={<SelectChatsIcon />} label={text(locale, "Select", "Auswählen")} shortcut="X" onClick={onSelect} />
      ) : null}
      {thread.status !== "archived" ? (
        <MenuItem icon={<ArchiveIcon />} label={text(locale, "Archive", "Archivieren")} shortcut="E" onClick={onArchive} />
      ) : null}
      <hr />
      <MenuItem icon={<ExportIcon />} label={text(locale, "Export evidence PDF", "Nachweis als PDF exportieren")} onClick={onExport} />
      <MenuItem icon={<BrainIcon />} label={text(locale, "Export analysis JSON", "Analyse als JSON exportieren")}
        onClick={onExportAnalysis} />
      {canDeleteThreads ? <DeleteSection onDelete={onDelete} /> : null}
    </div>,
    document.body,
  );
}
