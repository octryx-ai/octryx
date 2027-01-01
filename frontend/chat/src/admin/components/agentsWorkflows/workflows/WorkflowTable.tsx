// The Workflows list, the page's entry: every workflow with what tells them apart at a glance (name, status and
// version, when it last changed and by whom, how often it ran). A row opens the workflow on the canvas.
import type { KeyboardEvent } from "react";

import { TableFrame } from "../../../../foundry/TableFrame";
import { formatLocaleNumber, useLocale, type Locale } from "../../../../i18n/index";
import { StatusLabel } from "../../../../layout/StatusLabel";
import { lastChangedLabel, listedStatusLabel, type ListedWorkflow } from "./workflowListModel";
import { workflowProblemText, type WorkflowProblem } from "./workflowProblems";
import { workflowWords, type WorkflowWords } from "./workflowsText";

type RowActions = {
  onOpen: (item: ListedWorkflow) => void;
  // Switches a workflow on or off; without it there is no switch.
  onToggleActive?: (item: ListedWorkflow, active: boolean) => void;
};

type WorkflowTableProps = RowActions & {
  items: ListedWorkflow[];
  usageWindowDays: number;
  busyIds?: readonly string[];
  problem?: WorkflowProblem | null;
};

function columns(words: WorkflowWords, days: number, withSwitch: boolean) {
  return [
    { id: "workflow", label: words.workflow },
    { id: "status", label: words.status },
    ...(withSwitch ? [{ id: "active", label: words.active }] : []),
    { id: "changed", label: words.changed },
    { id: "by", label: words.by },
    { id: "runs", label: words.runs(days) },
  ];
}

type SwitchCellProps = {
  item: ListedWorkflow; busy: boolean; problem: WorkflowProblem | null; locale: Locale;
  onToggle: (item: ListedWorkflow, active: boolean) => void;
};

function SwitchCell({ item, busy, problem, locale, onToggle }: SwitchCellProps) {
  const words = workflowWords(locale);
  const { isActive } = item.row;
  return (
    <td role="cell" data-l={words.active} className="workflows-table__active" onClick={(event) => event.stopPropagation()} onKeyDown={(event) => event.stopPropagation()}>
      {/* aria-disabled, not disabled: the switch keeps the keyboard focus while it is saved. */}
      <label className="aw-switch">
        <input type="checkbox" role="switch" checked={isActive} aria-disabled={busy} aria-busy={busy}
          aria-label={words.switchLabel(item.title || item.key)} data-testid={`workflow-active-${item.key}`}
          onChange={(event) => { if (!busy) onToggle(item, event.target.checked); }} />
        <span>{isActive ? words.on : words.off}</span>
      </label>
      {problem ? (
        <p className="workflows-switch-problem" role="alert" data-testid={`workflow-problem-${item.key}`}>
          {workflowProblemText(locale, problem)}
        </p>
      ) : null}
    </td>
  );
}

export function WorkflowTable({
  items, usageWindowDays, onOpen, onToggleActive, busyIds = [], problem = null,
}: WorkflowTableProps) {
  const locale = useLocale();
  const words = workflowWords(locale);
  const onRowKey = (event: KeyboardEvent, item: ListedWorkflow) => {
    if (event.key !== "Enter" && event.key !== " ") return;
    event.preventDefault();
    onOpen(item);
  };
  const headings = columns(words, usageWindowDays, Boolean(onToggleActive));
  return (
    <TableFrame caption={words.listView} headings={headings} tableClass="admin-panel__table aw-cards aw-table workflows-table" hiddenClass="ds-visually-hidden">
      <tbody role="rowgroup">
        {items.map((item) => {
          const changed = lastChangedLabel(item, Date.now(), locale);
          const name = item.title || item.key;
          return (
            <tr key={item.id} role="row" tabIndex={0} onClick={() => onOpen(item)} onKeyDown={(event) => onRowKey(event, item)}
              data-testid={`workflow-row-${item.key}`} aria-label={words.open(name)}>
              <td role="cell" data-l={words.workflow} className="workflows-table__name"><div className="aw-name">{name}</div><div className="aw-sub aw-mono">{item.key}</div></td>
              <td role="cell" data-l={words.status} className="workflows-table__status">
                <StatusLabel label={listedStatusLabel(item, locale)} tone={item.row.status === "published" ? "neutral" : "attention"} />
              </td>
              {onToggleActive ? (
                <SwitchCell item={item} busy={busyIds.includes(item.id)} locale={locale} onToggle={onToggleActive}
                  problem={problem?.flowId === item.id ? problem : null} />
              ) : null}
              <td role="cell" data-l={words.changed} className="workflows-table__changed" title={changed.title || undefined}>{changed.text}</td>
              <td role="cell" data-l={words.by} className="workflows-table__by">{item.row.updatedBy ?? "—"}</td>
              <td role="cell" data-l={words.runs(usageWindowDays)} className="aw-num workflows-table__runs">{formatLocaleNumber(locale, item.row.used)}</td>
            </tr>
          );
        })}
      </tbody>
    </TableFrame>
  );
}
