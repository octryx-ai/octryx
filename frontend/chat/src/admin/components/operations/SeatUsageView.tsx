import { useOpsText } from "../observability/opsText";
import { useState, type ReactNode } from "react";

import { DataTable } from "../../../layout/DataTable";
import { EmptyLine } from "../../../layout/EmptyLine";
import { SeatCell } from "../../../features/cost/SeatCell";
import { seatHeading, unpricedHeading, usdText } from "../../../features/cost/seatEquivalent";
import { seatNote, type SeatPerson } from "../../../features/operations/seatUsageModel";
import { SeatPersonPanel } from "./SeatPersonPanel";
import type { SeatUsageState } from "./useSeatUsage";

// Operations › Costs › Seats by person: one row per person with what their seat calls would
// cost via the API at list price, their real API cost in its own column, seat calls, calls without a list price and
// limit hits. A row opens the person's seat accounts, models, Workspaces and last allowance in the side panel.

type Row = SeatPerson & { total?: boolean };

export function SeatUsageView({ state }: { state: SeatUsageState }) {
  const t = useOpsText();
  const [openId, setOpenId] = useState<string | null>(null);
  const { report, error } = state;
  if (error) return <EmptyLine text={error} action={{ label: t("Try again", "Erneut versuchen"), onClick: state.reload }} testId="seat-usage-error" />;

  const labels = report?.labels;
  const total: Row | null = report && report.people.length ? {
    userId: "__total", name: t("Total", "Gesamt"), seat: report.totals.seat, apiCostUsd: report.totals.apiCostUsd,
    seatCalls: report.totals.seatCalls, accounts: [], workspaces: [], allowance: [],
    limitHits: report.people.reduce((sum, person) => sum + person.limitHits, 0), total: true,
  } : null;
  const rows: Row[] = report ? [...report.people, ...(total ? [total] : [])] : [];
  const open = report?.people.find((person) => person.userId === openId) ?? null;

  return (
    <>
      <DataTable<Row>
        label={t("Seats by person", "Lizenzen nach Person")}
        testId="seat-usage-table"
        loading={report === null}
        loadingLabel={t("seat usage", "Lizenznutzung")}
        rows={rows}
        rowKey={(row) => row.userId}
        selectedKey={openId}
        onOpen={(row) => { if (!row.total) setOpenId(row.userId); }}
        empty={{ text: t("No seat call in this period.", "Keine Lizenzaufrufe in diesem Zeitraum."), testId: "seat-usage-empty" }}
        columns={[
          { key: "person", header: "Person", grow: true, clip: "20rem",
            render: (row) => <Strong total={row.total}><span title={row.name}>{row.name}</span></Strong> },
          { key: "seat", header: seatHeading(labels), nowrap: true, align: "end",
            render: (row) => <SeatCell figures={{ ...row.seat, unpricedCalls: 0 }} labels={labels} strong={row.total} /> },
          { key: "api", header: t("API cost", "API-Kosten"), nowrap: true, align: "end",
            render: (row) => <Strong total={row.total}>{usdText(row.apiCostUsd)}</Strong> },
          { key: "calls", header: t("Seat calls", "Lizenzaufrufe"), nowrap: true, align: "end",
            render: (row) => <Strong total={row.total}>{String(row.seatCalls)}</Strong> },
          { key: "unpriced", header: unpricedHeading(labels), nowrap: true, align: "end",
            render: (row) => <Strong total={row.total} muted={!row.seat.unpricedCalls}>{String(row.seat.unpricedCalls)}</Strong> },
          { key: "hits", header: t("Limit hits", "Limit erreicht"), nowrap: true, align: "end",
            render: (row) => <Strong total={row.total} muted={!row.limitHits}>{String(row.limitHits)}</Strong> },
        ]}
      />
      {report ? <p className="ops-muted" data-testid="seat-usage-note">{seatNote(report)}</p> : null}
      {open && report ? <SeatPersonPanel person={open} report={report} onClose={() => setOpenId(null)} /> : null}
    </>
  );
}

function Strong({ total, muted, children }: { total?: boolean; muted?: boolean; children: ReactNode }) {
  return <span className={`${total ? "ops-strong" : ""}${muted ? " ops-muted" : ""}`.trim() || undefined}>{children}</span>;
}
