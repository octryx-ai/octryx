// Parts of a sidebar thread group: the title row with its count, and the rows by time section with Load more.
import { Fragment, type ReactNode } from "react";

import type { ThreadSummary } from "../chatThreadTypes";
import { text, useLocale } from "../i18n/index";
import { GroupBanner, GroupCheckbox, type ThreadGroupBulk } from "./ThreadGroupBulkParts";
import { ThreadDraftRow } from "./ThreadDraftRow";
import type { ListedThreadGroup } from "./threadStatus";
import { threadSectionText, type ThreadSection } from "./threadTime";
import {
  ThreadChevronIcon as ChevronIcon,
  ThreadFolderIcon as FolderIcon,
} from "./threadSidebarIcons";

export function ThreadGroupTitle({
  group, bulk, open, searching, groupThreadCount, onToggle,
}: {
  group: ListedThreadGroup;
  bulk?: ThreadGroupBulk;
  open: boolean;
  searching: boolean;
  groupThreadCount: number;
  onToggle: () => void;
}) {
  const locale = useLocale();
  const shown = group.sessions.length;
  const groupCheckLabel =
    bulk && (bulk.checkState === "none" || bulk.checkState === "some")
      ? text(locale, `Select the ${shown} shown ${shown === 1 ? "chat" : "chats"} in ${group.projectName}`,
        `${shown === 1 ? "Den 1 angezeigten Chat" : `Die ${shown} angezeigten Chats`} in ${group.projectName} auswählen`)
      : text(locale, `Clear selection in ${group.projectName}`, `Auswahl in ${group.projectName} aufheben`);
  const matches = groupThreadCount === 1 ? "match" : "matches";
  const countLabel = group.statusFilter
    ? text(locale, `${shown} of ${groupThreadCount}`, `${shown} von ${groupThreadCount}`)
    : searching ? text(locale, `${groupThreadCount} ${matches}`, `${groupThreadCount} Treffer`) : groupThreadCount;
  return (
    <div className="thread-group__title">
      {bulk ? (
        <GroupCheckbox
          state={bulk.checkState}
          label={groupCheckLabel}
          onChange={bulk.onGroupCheck}
        />
      ) : null}
      <button
        type="button"
        className="thread-group__title-button"
        onClick={onToggle}
        aria-expanded={open}
      >
        <ChevronIcon open={open} />
        <FolderIcon />
        <div className="thread-group__title-copy">
          <span className="thread-group__title-name">
            {group.projectName}
          </span>
          <span className="thread-group__title-meta">
            {countLabel}
          </span>
        </div>
      </button>
    </div>
  );
}

function LoadMoreButton({ group, notShown, loadingMore, onLoadMore }: {
  group: ListedThreadGroup;
  notShown: number;
  loadingMore: boolean;
  onLoadMore: () => void;
}) {
  const locale = useLocale();
  const nextPage = Math.min(group.pageSize ?? 20, notShown);
  // Under a status filter the next page may hold no match, so the button loads instead of promising rows.
  const loadMoreLabel = group.statusFilter
    ? text(locale, `Load ${nextPage} more · ${notShown} not loaded`, `${nextPage} weitere laden · ${notShown} nicht geladen`)
    : text(locale, `Show ${nextPage} more · ${notShown} not shown`,
      `${nextPage} weitere anzeigen · ${notShown} nicht angezeigt`);
  return (
    <button
      type="button"
      className="thread-group__load-more"
      disabled={loadingMore}
      onClick={onLoadMore}
    >
      {loadingMore ? text(locale, "Loading…", "Wird geladen…") : loadMoreLabel}
    </button>
  );
}

export function ThreadGroupItems({
  group, bulk, sections, notShown, loadingMore, onDraftSelect, onLoadMore, renderThreadNode,
}: {
  group: ListedThreadGroup;
  bulk?: ThreadGroupBulk;
  sections: ThreadSection<ThreadSummary>[];
  notShown: number;
  loadingMore: boolean;
  onDraftSelect?: () => void;
  onLoadMore: () => void;
  renderThreadNode: (thread: ThreadSummary) => ReactNode;
}) {
  const locale = useLocale();
  return (
    <div className="thread-group__items">
      {bulk?.banner ? (
        <GroupBanner
          banner={bulk.banner}
          onSelectScope={bulk.onSelectScope}
          onClearScope={bulk.onClearScope}
        />
      ) : null}
      {/* Only rows (and plain section labels) are owned by the tree: ARIA tree children. */}
      <div
        className="thread-group__tree"
        role="tree"
        aria-label={text(locale, `Chats in ${group.projectName}`, `Chats in ${group.projectName}`)}
        aria-multiselectable={Boolean(bulk)}
      >
        {onDraftSelect && !bulk ? (
          <>
            <div className="thread-group__section-label">{threadSectionText("Today", locale)}</div>
            <ThreadDraftRow onSelect={onDraftSelect} />
          </>
        ) : null}
        {sections.map((section) => (
          <Fragment key={section.label}>
            {section.label === "Today" && onDraftSelect && !bulk ? null : (
              <div className="thread-group__section-label">{threadSectionText(section.label, locale)}</div>
            )}
            {section.threads.map((thread) => renderThreadNode(thread))}
          </Fragment>
        ))}
      </div>
      {group.hasMore && notShown > 0 ? (
        <LoadMoreButton group={group} notShown={notShown} loadingMore={loadingMore} onLoadMore={onLoadMore} />
      ) : null}
    </div>
  );
}
