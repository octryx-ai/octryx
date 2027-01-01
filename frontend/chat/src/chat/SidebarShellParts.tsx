// Presentational parts of the chat sidebar: the pane header, the count row and the thread list body.
import type { ReactNode, RefObject } from "react";

import type { ThreadGroup } from "../chatThreadTypes";
import { text, useLocale } from "../i18n/index";
import { ThreadDraftRow } from "./ThreadDraftRow";
import { ArchiveIcon, PlusIcon } from "./ChatShellIcons";
import { chatCount } from "./threadBulkText";
import { InfoIcon, SelectChatsIcon } from "./threadSidebarIcons";

function SidebarCollapseIcon({ collapsed }: { collapsed: boolean }) {
  return (
    <svg viewBox="0 0 20 20" aria-hidden="true">
      <path d={collapsed ? "M7 5l5 5-5 5" : "M13 5l-5 5 5 5"} />
    </svg>
  );
}

export function SidebarHeader({
  dashboardUrl,
  collapsed,
  onToggleCollapsed,
}: {
  dashboardUrl: string | undefined;
  collapsed: boolean;
  onToggleCollapsed: () => void;
}) {
  const locale = useLocale();
  const collapseLabel = collapsed
    ? text(locale, "Expand chats", "Chats ausklappen")
    : text(locale, "Collapse chats", "Chats einklappen");
  return (
    <div className="sidebar__header">
      <div className="sidebar__chrome sidebar__chrome--chat-workspace">
        <a
          className="brand brand--chat-workspace"
          href={dashboardUrl || "/chat"}
        >
          <div className="brand__copy">
            <div className="brand__title">Chats</div>
          </div>
        </a>
        <button
          type="button"
          className="sidebar__collapse-btn"
          onClick={onToggleCollapsed}
          aria-expanded={!collapsed}
          aria-label={collapseLabel}
          title={collapseLabel}
        >
          <SidebarCollapseIcon collapsed={collapsed} />
        </button>
      </div>
    </div>
  );
}

type SidebarSectionActionsProps = {
  legendButtonRef: RefObject<HTMLButtonElement>;
  legendOpen: boolean;
  onToggleLegend: () => void;
  onSelectChats: () => void;
  onNewChat: () => void;
};

function SidebarSectionActions({
  legendButtonRef,
  legendOpen,
  onToggleLegend,
  onSelectChats,
  onNewChat,
}: SidebarSectionActionsProps) {
  const locale = useLocale();
  const legendLabel = text(locale, "What the row markers mean", "Bedeutung der Zeilensymbole");
  const selectLabel = text(locale, "Select chats", "Chats auswählen");
  const newChatLabel = text(locale, "New chat", "Neuer Chat");
  return (
    <div className="sidebar__section-actions">
      <button
        ref={legendButtonRef}
        type="button"
        className="icon-button sidebar__icon-btn"
        title={legendLabel}
        aria-label={legendLabel}
        aria-expanded={legendOpen}
        onClick={onToggleLegend}
      >
        <InfoIcon />
      </button>
      <button
        type="button"
        className="icon-button sidebar__icon-btn"
        title={selectLabel}
        aria-label={selectLabel}
        aria-pressed={false}
        onClick={onSelectChats}
      >
        <SelectChatsIcon />
      </button>
      <button
        type="button"
        className="icon-button sidebar__icon-btn"
        title={newChatLabel}
        aria-label={newChatLabel}
        onClick={onNewChat}
      >
        <PlusIcon />
      </button>
    </div>
  );
}

export function SidebarSectionRow({
  threadCountLabel,
  groupCountLabel,
  ...actions
}: SidebarSectionActionsProps & {
  threadCountLabel: string;
  groupCountLabel: string;
}) {
  return (
    <div className="sidebar__section-row">
      {/* The pane's title above already says "Chats"; this line only counts. */}
      <div className="sidebar__section-heading">
        <div className="sidebar__section-meta">
          {threadCountLabel} · {groupCountLabel}
        </div>
      </div>
      <SidebarSectionActions {...actions} />
    </div>
  );
}

function OtherGroups({ otherGroups, otherThreadCount, renderGroup, narrowed }: {
  otherGroups: ThreadGroup[];
  otherThreadCount: number;
  renderGroup: (group: ThreadGroup) => ReactNode;
  narrowed: boolean;
}) {
  const locale = useLocale();
  return (
    <details
      className="sidebar__other-groups"
      open={narrowed || undefined}
    >
      <summary>
        {text(locale, "Other workspaces (inactive or unavailable)", "Andere Arbeitsbereiche (inaktiv oder nicht verfügbar)")}
        {" · "}{otherGroups.length}{" · "}{chatCount(otherThreadCount, locale)}
      </summary>
      {otherGroups.map(renderGroup)}
    </details>
  );
}

export function SidebarThreadList({
  showStandaloneDraft,
  onNewChat,
  activeGroups,
  otherGroups,
  otherThreadCount,
  isEmpty,
  renderGroup,
  narrowed,
  emptyText,
  showArchivedLink,
  archivedCount,
  onOpenArchived,
}: {
  showStandaloneDraft: boolean;
  onNewChat: () => void;
  activeGroups: ThreadGroup[];
  otherGroups: ThreadGroup[];
  otherThreadCount: number;
  /** No chat to show; a status filter can still list groups with unloaded chats. */
  isEmpty: boolean;
  renderGroup: (group: ThreadGroup) => ReactNode;
  /** A search or a status filter is active: folded groups open. */
  narrowed: boolean;
  emptyText: string;
  showArchivedLink: boolean;
  archivedCount: number;
  onOpenArchived: () => void;
}) {
  const locale = useLocale();
  return (
    <>
    {showStandaloneDraft ? (
      <div role="tree" aria-label={text(locale, "New chat", "Neuer Chat")}>
        <ThreadDraftRow onSelect={onNewChat} />
      </div>
    ) : null}
    {isEmpty ? <div className="sidebar__empty" role="status">{emptyText}</div> : null}
    {activeGroups.map(renderGroup)}
    {otherGroups.length ? (
      <OtherGroups otherGroups={otherGroups} otherThreadCount={otherThreadCount} renderGroup={renderGroup}
        narrowed={narrowed} />
    ) : null}
    {showArchivedLink ? (
      <button type="button" className="sidebar__archived-link" onClick={onOpenArchived}>
        <ArchiveIcon />
        <span>{text(locale, "Archived chats", "Archivierte Chats")}</span>
        <span className="thread-group__title-meta">{archivedCount}</span>
      </button>
    ) : null}
    </>
  );
}
