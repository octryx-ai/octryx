import { useState } from "react";

import { text, useLocale, type Locale } from "../../i18n/index";
import type { WorkWorkflowDefinition } from "../../features/work/workSyncWorkflowTypes";
import { isIncidentSource, sourceLabel } from "./incident/workSourceModel";
import { ExceptionBadges } from "./WorkBadges";
import { WorkEmptyState, type WorkEmptyProps } from "./WorkEmptyState";
import { WorkSourceLink } from "./WorkSourceLink";
import { assigneeText, stillReasonText, workStateText } from "./workBadgeText";
import { workBoardColumns, type WorkBoardColumn } from "./workBoardColumns";
import { attentionFirst } from "./workItemAttention";
import { workItemExceptions } from "./workItemExceptions";
import type { WorkItem } from "./workItemTypes";

type OpenItem = (item: WorkItem) => void;

type WorkBoardProps = {
  items: WorkItem[];
  hasIntakes: boolean;
  onOpenItem: OpenItem;
  workflows?: WorkWorkflowDefinition[];
} & WorkEmptyProps;

export function WorkBoard({ items, hasIntakes, onOpenItem, workflows = [], gap = "empty", onEmptyAction }: WorkBoardProps) {
  const locale = useLocale();
  // Empty columns are hidden but counted, and Done is folded with its count, so the open work fits the page.
  const [showEmpty, setShowEmpty] = useState(false);
  const [showDone, setShowDone] = useState(false);
  if (items.length === 0) return <WorkEmptyState hasIntakes={hasIntakes} gap={gap} onAction={onEmptyAction} />;
  const all = workBoardColumns(items, workflows);
  const filled = all.filter((column) => column.items.length > 0);
  const columns = showEmpty ? all : filled;
  return (
    <>
      {filled.length < all.length ? (
        <div className="work-board__note" data-testid="board-empty-states">
          <span>{emptyColumnsText(locale, all.length, all.length - filled.length, showEmpty)}</span>
          <button type="button" className="work-area__button" aria-pressed={showEmpty} onClick={() => setShowEmpty((value) => !value)}>
            {showEmpty ? text(locale, "Hide empty columns", "Leere Spalten ausblenden") : text(locale, "Show all columns", "Alle Spalten anzeigen")}
          </button>
        </div>
      ) : null}
      <div className="work-board" style={{ gridTemplateColumns: `repeat(${columns.length}, minmax(13rem, 1fr))` }}>
        {columns.map((column) => (
          <BoardColumn key={column.key} column={column} showDone={showDone} onShowDone={setShowDone} onOpenItem={onOpenItem} />
        ))}
      </div>
    </>
  );
}

function emptyColumnsText(locale: Locale, total: number, empty: number, shown: boolean): string {
  if (shown) return text(locale, `Showing all ${total} columns.`, `Alle ${total} Spalten werden angezeigt.`);
  return text(locale, `${empty} empty ${empty === 1 ? "column" : "columns"} hidden.`,
    `${empty} leere ${empty === 1 ? "Spalte" : "Spalten"} ausgeblendet.`);
}

function BoardColumn({ column, showDone, onShowDone, onOpenItem }: {
  column: WorkBoardColumn;
  showDone: boolean;
  onShowDone: (show: boolean) => void;
  onOpenItem: OpenItem;
}) {
  const locale = useLocale();
  const items = attentionFirst(column.items);
  const isDone = column.key === "done" && items.length > 0;
  const folded = isDone && !showDone;
  const label = workStateText(locale, column.key, column.label);
  const outside = text(locale, "A state outside the workflow states", "Ein Status außerhalb der Workflow-Status");
  return (
    <section className="work-board__column" aria-label={label} data-state={column.key} data-folded={folded || undefined}>
      <header title={column.outsideVocabulary ? outside : undefined}>
        <span>{label}</span>
        <strong>{items.length}</strong>
      </header>
      <div className="work-board__cards">
        {folded ? null : items.map((item) => <WorkCard key={item.id} item={item} onOpenItem={onOpenItem} />)}
        {isDone ? (
          <button type="button" className="work-area__button" data-testid="board-done-toggle" aria-expanded={showDone}
            onClick={() => onShowDone(!showDone)}>
            {showDone ? text(locale, "Fold done", "Erledigte einklappen")
              : text(locale, `Show ${items.length} done`, `${items.length} erledigte anzeigen`)}
          </button>
        ) : null}
      </div>
    </section>
  );
}

// The column names the state, so the card does not repeat it; badges only for exceptions.
function WorkCard({ item, onOpenItem }: { item: WorkItem; onOpenItem: OpenItem }) {
  const locale = useLocale();
  const exceptions = workItemExceptions(item);
  const reason = stillReasonText(locale, item);
  const tone = exceptions.find((entry) => entry.tone !== "running")?.tone;
  return (
    <div className="work-card-shell" data-tone={tone}>
      <button type="button" className="work-card" data-work-item-id={item.id} onClick={() => onOpenItem(item)}>
        <span className="work-card__topline">
          <span className="work-card__key">{item.source_key}</span>
          <span>
            {isIncidentSource(item) ? <span className="work-badge work-badge--neutral" data-testid="work-source-badge">{sourceLabel(item.source_type)}</span> : null}
            <ExceptionBadges exceptions={exceptions} />
          </span>
        </span>
        <span className="work-card__title" title={item.title}>{item.title}</span>
        {reason ? <span className="work-card__reason">{reason}</span> : null}
        <span className="work-card__meta">
          <span>{assigneeText(locale, item)}</span>
        </span>
      </button>
      <WorkSourceLink item={item} />
    </div>
  );
}
