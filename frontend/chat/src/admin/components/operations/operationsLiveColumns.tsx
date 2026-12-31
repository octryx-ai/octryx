import { lastSeen, liveState } from "./liveText";
import { currentText } from "../observability/opsText";
// The columns of the runs table in Operations › Live: run (with the item toggle), state, step, where, last sign of
// life, cost and the main action.
import type { DataTableColumn } from "../../../layout/DataTable";
import { StatusLabel } from "../../../layout/StatusLabel";
import { itemStateLabel, jobText, liveAge, runStateLabel } from "../../../features/operations/operationsWords";
import { itemLastSeen, openHref, runMainAction } from "../../../features/operations/operationsActions";
import { type OperationsLive, type OpsRun } from "../../../features/operations/operationsTypes";
import { CostCell, ItemCell, Muted, RunCell, WhereCell, type Row } from "./OperationsLiveCells";

export function liveColumns({ live, elapsed, expanded, onToggle }: {
  live: OperationsLive | null;
  elapsed: number;
  expanded: (run: OpsRun) => boolean;
  onToggle: (run: OpsRun) => void;
}): DataTableColumn<Row>[] {
  return [
    { key: "run", header: currentText("Run", "Lauf"), grow: true, minWidth: "13rem", render: (row) => row.kind === "run"
      ? <RunCell run={row.run} open={expanded(row.run)} onToggle={() => onToggle(row.run)} />
      : <ItemCell item={row.item} /> },
    { key: "state", header: currentText("State", "Status"), nowrap: true, render: (row) => {
      const state = row.kind === "run"
        ? runStateLabel({ ...row.run, idleSeconds: row.run.idleSeconds === null ? null : row.run.idleSeconds + Math.round(elapsed) })
        : itemStateLabel(row.item);
      return <StatusLabel label={liveState(state.label)} tone={state.tone} title={state.title} />;
    } },
    { key: "step", header: currentText("Step", "Schritt"), clip: "11rem", render: (row) => {
      const value = row.kind === "run" ? row.run.currentNode : jobText(row.item.job);
      return value ? <span title={value}>{value}</span> : <Muted text={currentText("Not started", "Nicht gestartet")} />;
    } },
    { key: "where", header: currentText("Where", "Ausführung"), clip: "11rem", render: (row) => <WhereCell row={row} devices={live?.devices ?? []} /> },
    { key: "seen", header: currentText("Last sign of life", "Letzte Aktivität"), nowrap: true, render: (row) => {
      const at = row.kind === "run" ? row.run.lastEventAt : itemLastSeen(row.item);
      const text = lastSeen(liveAge(at, live?.generatedAt ?? null, elapsed));
      return text || <Muted text={currentText("No event yet", "Noch kein Ereignis")} />;
    } },
    // The run's API cost and under it, on its own line, what its seat calls would cost via the API at list price
    // (never one sum). An item row shows neither: its device job reports one figure that mixes both.
    { key: "cost", header: currentText("API cost · seat", "API-Kosten · Lizenz"), nowrap: true, align: "end", render: (row) =>
      row.kind === "run" ? <CostCell run={row.run} /> : null },
    { key: "open", header: currentText("Action", "Aktion"), nowrap: true, render: (row) => {
      if (row.kind === "item") return null;
      const main = runMainAction(row.run);
      return main ? (
        <a className={`ds-btn ds-btn--sm${main.label === "Answer" ? " ds-btn--primary" : ""}`} data-testid="ops-open"
          href={openHref(row.run.sessionId, row.run.workspace?.id)}>{currentText(main.label, main.label === "Answer" ? "Antworten" : "Öffnen")}</a>
      ) : null;
    } },
  ];
}
