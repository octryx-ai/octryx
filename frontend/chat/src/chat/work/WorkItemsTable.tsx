import { useState } from "react";

import { text, useLocale, type Locale } from "../../i18n/index";
import { TimeText } from "../../features/format/TimeText";
import type { WorkWorkflowDefinition } from "../../features/work/workSyncWorkflowTypes";
import { DataTable, type DataTableColumn } from "../../layout/DataTable";
import { StatusLabel } from "../../layout/StatusLabel";
import { ExceptionBadges } from "./WorkBadges";
import { WorkEmptyState, type WorkEmptyProps } from "./WorkEmptyState";
import { WorkSourceLink } from "./WorkSourceLink";
import { assigneeText, itemStateText, stillReasonText } from "./workBadgeText";
import { workStateKey } from "./workBoardColumns";
import { firstException } from "./workItemExceptions";
import { ourStateTone } from "./workItemState";
import type { WorkItem } from "./workItemTypes";
import { WORK_TABLE_PAGE_SIZE, workTableRows } from "./workTableRows";

type WorkTableProps = {
  items: WorkItem[];
  hasIntakes: boolean;
  onOpenItem: (item: WorkItem) => void;
  workflows?: WorkWorkflowDefinition[];
  selectedId?: string | null;
  // A state filter already chose the items, so Done is not hidden again.
  showDoneDefault?: boolean;
} & WorkEmptyProps;

function tableColumns(locale: Locale, workflows: WorkWorkflowDefinition[]): DataTableColumn<WorkItem>[] {
  return [
    { key: "issue", header: text(locale, "Issue", "Vorgang"), grow: true, render: (item) => (
      <span className="work-table__issue">
        <strong>{item.source_key}</strong>
        <span title={item.title}>{item.title}</span>
        <WorkSourceLink item={item} />
      </span>
    ) },
    { key: "state", header: text(locale, "State", "Status"), nowrap: true,
      render: (item) => <StatusLabel label={itemStateText(locale, item, workflows)} tone={ourStateTone(item)} /> },
    { key: "assignee", header: text(locale, "Assignee", "Zugewiesen an"), nowrap: true, render: (item) => assigneeText(locale, item) },
    { key: "attention", header: text(locale, "Needs attention", "Handlungsbedarf"), minWidth: "11rem", render: (item) => {
      const exception = firstException(item);
      const reason = stillReasonText(locale, item);
      return exception ? (
        <>
          <ExceptionBadges exceptions={[exception]} />
          {reason ? <span className="work-card__reason">{` ${reason}`}</span> : null}
        </>
      ) : null;
    } },
    { key: "updated", header: text(locale, "Updated", "Aktualisiert"), nowrap: true, render: (item) => (
      <span className="work-table__time">
        <TimeText value={item.last_source_updated_at || item.updated_at} fallback={text(locale, "Never", "Nie")} />
      </span>
    ) },
  ];
}

export function WorkTable({ items, hasIntakes, onOpenItem, workflows = [], gap = "empty", onEmptyAction, selectedId = null,
  showDoneDefault = false }: WorkTableProps) {
  const locale = useLocale();
  const [showDone, setShowDone] = useState(showDoneDefault);
  const [page, setPage] = useState(0);
  if (items.length === 0) return <WorkEmptyState hasIntakes={hasIntakes} gap={gap} onAction={onEmptyAction} />;
  const { rows, doneHidden } = workTableRows(items, showDone);
  const doneCount = items.filter((item) => workStateKey(item.work_state) === "done").length;
  const pages = Math.max(1, Math.ceil(rows.length / WORK_TABLE_PAGE_SIZE));
  const current = Math.min(page, pages - 1);
  const first = current * WORK_TABLE_PAGE_SIZE;
  const shown = rows.slice(first, first + WORK_TABLE_PAGE_SIZE);
  const toggleDone = () => { setShowDone((value) => !value); setPage(0); };
  return (
    <div className="work-table-view" data-testid="work-table">
      {doneCount > 0 ? (
        <div className="work-table__bar" data-testid="work-table-done">
          <span>{doneText(locale, showDone, doneCount, doneHidden)}</span>
          <button type="button" className="work-area__button" aria-pressed={showDone} onClick={toggleDone}>
            {showDone ? text(locale, "Hide done", "Erledigte ausblenden") : text(locale, "Show done", "Erledigte anzeigen")}
          </button>
        </div>
      ) : null}
      <DataTable label={text(locale, "Work items", "Vorgänge")} columns={tableColumns(locale, workflows)} rows={shown}
        rowKey={(item) => item.id} onOpen={onOpenItem} selectedKey={selectedId} testId="work-table-rows"
        empty={{ text: text(locale, "Every item here is done.", "Alle Vorgänge hier sind erledigt.") }} />
      {pages > 1 ? (
        <nav className="work-table__pager" aria-label={text(locale, "Work item pages", "Seiten der Vorgänge")} data-testid="work-table-pager">
          <span>{`${first + 1}–${first + shown.length} ${text(locale, "of", "von")} ${rows.length}`}</span>
          <button type="button" className="work-area__button" disabled={current === 0} onClick={() => setPage(current - 1)}>
            {text(locale, "Previous", "Zurück")}
          </button>
          <button type="button" className="work-area__button" disabled={current >= pages - 1} onClick={() => setPage(current + 1)}>
            {text(locale, "Next", "Weiter")}
          </button>
        </nav>
      ) : null}
    </div>
  );
}

function doneText(locale: Locale, shown: boolean, count: number, hidden: number): string {
  if (shown) return text(locale, `Done items shown (${count}).`, `Erledigte Vorgänge angezeigt (${count}).`);
  return text(locale, `${hidden} done ${hidden === 1 ? "item" : "items"} hidden.`,
    `${hidden} ${hidden === 1 ? "erledigter Vorgang" : "erledigte Vorgänge"} ausgeblendet.`);
}
