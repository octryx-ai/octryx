import { OpsRefresh } from "../observability/OpsRefresh";
import { useOpsText, currentText } from "../observability/opsText";
import { useCallback, useEffect, useRef, useState } from "react";

import { DataTable, type DataTableColumn } from "../../../layout/DataTable";
import { EmptyLine } from "../../../layout/EmptyLine";
import { SegmentedTabs, type SegmentedTabsProps } from "../../../layout/SegmentedTabs";
import { useActiveWorkspace } from "../../../features/workspace/useActiveWorkspace";
import { ChooseWorkspaceLine } from "../../../features/workspace/ChooseWorkspaceLine";
import { SeatCell } from "../../../features/cost/SeatCell";
import { seatHeading } from "../../../features/cost/seatEquivalent";
import { loadCosts, loadRunSession } from "../../../features/operations/operationsApi";
import {
  costCell,
  deliveredText,
  GROUP_TABS,
  PERIOD_TABS,
  perDeliveredText,
  periodText,
  rowLink,
  type CostGroup,
  type CostReport,
  type CostRow,
} from "../../../features/operations/costsModel";
import { openHref } from "../../../features/operations/operationsActions";
import { rememberRow, useOpsView, useReturnToRow } from "../observability/obView";
import { SeatUsageView } from "./SeatUsageView";
import { useSeatUsage } from "./useSeatUsage";
import "./operations.css";

// Operations › Costs: what the runs of a period cost and what they delivered, per
// workflow, work item, run, person or Workspace; one table sorted by cost with a total row. Platform admins can widen
// it to all Workspaces, like Live; the server refuses everyone outside the Problems scope (shown verbatim).
// Two views: "API cost" (the report; the seat's API equivalent in its own column, never summed
// in) and "Seats by person" (what each person's seat calls would cost via the API at list price). The second is hidden
// while the server has no seat-usage route.

type WorkspaceRef = { id: string; name: string; is_default?: boolean };
type Scope = "workspace" | "all";
type Row = CostRow & { total?: boolean };
type View = "api" | "seats";
type CostsView = { scope: Scope; days: number; group: CostGroup; view: View };
const groupTabs = () => GROUP_TABS.map((entry) => ({
  ...entry, label: currentText(entry.label, entry.key === "run" ? "Lauf" : entry.key === "work_item" ? "Vorgang" : entry.label),
}));

const COSTS_VIEW: CostsView = { scope: "all", days: 30, group: "workflow", view: "api" };

// The cost report of the chosen Workspace (or all), period and group; nothing is loaded without a Workspace.
function useCostReport({ all, workspaceId, days, group }: { all: boolean; workspaceId: string; days: number; group: CostGroup }) {
  const [report, setReport] = useState<CostReport | null>(null);
  const [error, setError] = useState("");

  // Only the newest request counts: a late answer must not put another period's totals under this one.
  const request = useRef(0);
  const load = useCallback(async () => {
    request.current += 1;
    const mine = request.current;
    if (!all && !workspaceId) return;
    setReport(null);
    setError("");
    try {
      const next = await loadCosts({ workspaceId, days, group });
      if (mine === request.current) setReport(next);
    } catch (failure) {
      if (mine === request.current) setError(failure instanceof Error && failure.message ? failure.message : currentText("The costs could not be loaded.", "Die Kosten konnten nicht geladen werden."));
    }
  }, [all, workspaceId, days, group]);

  useEffect(() => { void load(); }, [load]);
  return { report, error, load };
}

export function OperationsCostsPage({ projects, isAdmin = false }: { projects: WorkspaceRef[]; isAdmin?: boolean }) {
  const t = useOpsText();
  const VIEW_TABS = [{ key: "api", label: t("API cost", "API-Kosten") }, { key: "seats", label: t("Seats by person", "Lizenzen nach Person") }];
  const [activeId] = useActiveWorkspace(projects);
  const { view: { scope, days, group, view }, change } = useOpsView<CostsView>("costs", COSTS_VIEW);
  const [notice, setNotice] = useState("");
  const active = projects.find((project) => project.id === activeId) ?? null;
  const all = isAdmin && (scope === "all" || !active);
  const workspaceId = all ? "" : active?.id ?? "";
  const { report, error, load } = useCostReport({ all, workspaceId, days, group });
  useReturnToRow("costs", report !== null);
  const seats = useSeatUsage({ workspaceId, days, ready: all || Boolean(workspaceId) });
  const shown: View = seats.missing ? "api" : view;

  const openRun = (runId: string, label: string) => openRunChat(runId, label, workspaceId, setNotice);

  if (!all && !workspaceId) {
    return (
      <section className="ops-page" data-testid="operations-costs">
        <ChooseWorkspaceLine projects={projects} purpose={t("to see its costs", "um seine Kosten zu sehen")} />
      </section>
    );
  }

  return (
    <section className="ops-page" data-testid="operations-costs">
      {seats.missing ? null : (
        <div className="ops-view-switch">
          <SegmentedTabs label={t("Cost view", "Kostenansicht")} idPrefix="costs-view" testId="costs-view"
            value={shown} onChange={(key) => change({ view: key as View })} tabs={VIEW_TABS} />
        </div>
      )}
      <CostsToolbar isAdmin={isAdmin} active={active} all={all} days={days} group={group} shown={shown}
        refreshing={shown === "seats" ? !seats.report && !seats.error : !report && !error}
        onRefresh={shown === "seats" ? seats.reload : () => void load()}
        onScope={(next) => change({ scope: next })} onDays={(next) => change({ days: next })} onGroup={(next) => change({ group: next })} />
      {notice ? <p className="ops-notice" role="status">{notice}</p> : null}
      {shown === "seats" ? <SeatUsageView state={seats} /> : error ? (
        <EmptyLine text={error} action={{ label: t("Try again", "Erneut versuchen"), onClick: () => void load() }} testId="costs-error" />
      ) : (
        <CostsTable report={report} days={days} group={group} workspaceId={workspaceId} onOpenRun={openRun} />
      )}
      {shown === "api" && report && !error ? <p className="ops-muted" data-testid="costs-period-text">{t(periodText(report),
        `Läufe der letzten ${report.days} Tage nach API-Kosten. Lizenzaufrufe erzeugen keine zusätzlichen API-Kosten. Der Vergleich zum Listenpreis ist separat ausgewiesen.`)}</p> : null}
    </section>
  );
}

// Opens the run's main chat, or says why it cannot.
async function openRunChat(runId: string, label: string, workspaceId: string, setNotice: (notice: string) => void) {
  setNotice("");
  try {
    const session = await loadRunSession(runId);
    if (session) {
      rememberRow("costs", runId);
      window.location.assign(openHref(session, workspaceId || undefined));
    } else setNotice(currentText(`“${label}” has no chat to open.`, `Für „${label}“ gibt es keinen Chat.`));
  } catch (failure) {
    setNotice(failure instanceof Error && failure.message ? failure.message : currentText("The run could not be opened.", "Der Lauf konnte nicht geöffnet werden."));
  }
}

// One table sorted by cost, with a total row when there are rows.
function CostsTable({ report, days, group, workspaceId, onOpenRun }: {
  report: CostReport | null;
  days: number;
  group: CostGroup;
  workspaceId: string;
  onOpenRun: (runId: string, label: string) => Promise<void>;
}) {
  const t = useOpsText();
  const rows: Row[] = report ? [...report.rows, ...(report.rows.length ? [{ ...report.totals, total: true }] : [])] : [];
  const groupLabel = groupTabs().find((tab) => tab.key === group)?.label ?? t("Group", "Gruppe");
  return (
    <DataTable<Row>
      label={t("Costs", "Kosten")}
      testId="costs-table"
      loading={report === null}
      loadingLabel={t("the costs", "Kosten")}
      rows={rows}
      rowKey={(row) => (row.total ? "__total" : row.key || `none-${row.label}`)}
      empty={{ text: t(`No run started in the last ${days} days.`, `In den letzten ${days} Tagen wurde kein Lauf gestartet.`), testId: "costs-empty" }}
      columns={costColumns(groupLabel, (row) => <CostLabel row={row} group={group} workspaceId={workspaceId} onOpenRun={onOpenRun} />)}
    />
  );
}

function CostsToolbar({ isAdmin, active, all, days, group, shown, onScope, onDays, onGroup, onRefresh, refreshing }: {
  isAdmin: boolean;
  active: WorkspaceRef | null;
  all: boolean;
  days: number;
  group: CostGroup;
  shown: View;
  onRefresh: () => void;
  refreshing: boolean;
  onScope: (scope: Scope) => void;
  onDays: (days: number) => void;
  onGroup: (group: CostGroup) => void;
}) {
  const t = useOpsText();
  return (
    <div className="ops-toolbar ops-toolbar--fields">
      <div className="ops-toolbar__start">
        {isAdmin ? (
          <LabelledTabs label="Workspaces" idPrefix="costs-scope" testId="costs-scope"
            value={all ? "all" : "workspace"} onChange={(key) => onScope(key as Scope)}
            tabs={[...(active ? [{ key: "workspace", label: active.name }] : []), { key: "all", label: t("All workspaces", "Alle Workspaces") }]} />
        ) : null}
        <LabelledTabs label={t("Period", "Zeitraum")} idPrefix="costs-period" testId="costs-period"
          value={String(days)} onChange={(key) => onDays(Number(key))} tabs={PERIOD_TABS.map((item) => ({ ...item, label: t(item.label, `${item.key} Tage`) }))} />
      </div>
      {shown === "api" ? (
        <LabelledTabs label={t("Group by", "Gruppieren nach")} idPrefix="costs-group" testId="costs-group"
          value={group} onChange={(key) => onGroup(key as CostGroup)} tabs={groupTabs()} />
      ) : null}
      <OpsRefresh busy={refreshing} onRefresh={onRefresh} />
    </div>
  );
}

// A filter row under its visible label; the row already carries the same accessible name.
function LabelledTabs(props: SegmentedTabsProps) {
  return (
    <div className="ops-field">
      <span className="ops-field__label" aria-hidden="true">{props.label}</span>
      <SegmentedTabs {...props} size="small" />
    </div>
  );
}

// The first cell: the total, a link to the work item, a button that opens the run's chat, or the plain label.
function CostLabel({ row, group, workspaceId, onOpenRun }: {
  row: Row;
  group: CostGroup;
  workspaceId: string;
  onOpenRun: (runId: string, label: string) => Promise<void>;
}) {
  const t = useOpsText();
  if (row.total) return <span className="ops-strong">{t("Total", "Gesamt")}</span>;
  const link = rowLink(group, row, workspaceId);
  if (link?.kind === "href") return <a className="ds-link-button" href={link.href} title={row.label}
    onClick={() => rememberRow("costs", row.key)}>{row.label}</a>;
  if (link?.kind === "run") {
    return <button type="button" className="ds-link-button" title={t(`Open ${row.label}`, `${row.label} öffnen`)}
      onClick={() => void onOpenRun(link.runId, row.label)}>{row.label}</button>;
  }
  return <span title={row.label}>{row.label}</span>;
}

function costColumns(groupLabel: string, label: (row: Row) => JSX.Element): DataTableColumn<Row>[] {
  return [
    { key: "label", header: groupLabel, grow: true, clip: "28rem", render: label },
    { key: "cost", header: currentText("API cost", "API-Kosten"), nowrap: true, align: "end", render: (row) => <Strong total={row.total}>{costCell(row.costUsd)}</Strong> },
    { key: "seat", header: seatHeading(), nowrap: true, align: "end", render: (row) => <SeatCell figures={row.seat} strong={row.total} /> },
    { key: "runs", header: currentText("Runs", "Läufe"), nowrap: true, align: "end", render: (row) => <Strong total={row.total}>{String(row.runs)}</Strong> },
    { key: "delivered", header: currentText("Delivered", "Ausgeliefert"), nowrap: true, align: "end", render: (row) => <Strong total={row.total}>{currentText(deliveredText(row), `${row.delivered} von ${row.runs}`)}</Strong> },
    { key: "prs", header: "Pull requests", nowrap: true, align: "end", render: (row) => <Strong total={row.total}>{String(row.pullRequests)}</Strong> },
    { key: "per", header: currentText("API cost per delivered run", "API-Kosten pro ausgeliefertem Lauf"), nowrap: true, align: "end", render: (row) => {
      const value = perDeliveredText(row);
      return <Strong total={row.total} muted={value === "—"}>{value}</Strong>;
    } },
  ];
}

function Strong({ total, muted, children }: { total?: boolean; muted?: boolean; children: string }) {
  return <span className={`${total ? "ops-strong" : ""}${muted ? " ops-muted" : ""}`.trim() || undefined}>{children}</span>;
}
