import { useOpsText } from "../observability/opsText";
// Cells of the Operations live runs table: run and item names, where they work, cost, plus the state counts.
import { hasSeat, seatSentence, seatShort } from "../../../features/cost/seatEquivalent";
import { costText, countTiles, itemMeta, runMeta } from "../../../features/operations/operationsWords";
import { itemWhereText, whereText } from "../../../features/operations/operationsWhere";
import { type OperationsLive, type OpsDevice, type OpsItem, type OpsRun } from "../../../features/operations/operationsTypes";

export type Row = { kind: "run"; run: OpsRun } | { kind: "item"; run: OpsRun; item: OpsItem };

export function Muted({ text }: { text: string }) {
  return <span className="ops-muted">{text}</span>;
}

const countsDe: Record<string, string> = {
  working: "In Arbeit", needs_you: "Eingabe nötig", silent: "Ohne Rückmeldung", looping: "Schleife",
  problem: "Problem", stopped: "Angehalten", cost: "API-Kosten, letzte 24 Std.", seat: "Lizenz zum API-Listenpreis, letzte 24 Std.",
};

export function CountBar({ live }: { live: OperationsLive }) {
  const t = useOpsText();
  return (
    <ul className="ops-counts" aria-label={t("Runs by state", "Läufe nach Status")} data-testid="ops-counts">
      {countTiles(live.counts).map((tile) => (
        <li key={tile.key} className={`ds-card ops-count ops-count--${tile.tone}`} data-tone={tile.tone}>
          <span className="ops-count__label">{t(tile.label, countsDe[tile.key] ?? tile.label)}</span>
          <span className="ops-count__value">{tile.value}</span>
        </li>
      ))}
    </ul>
  );
}

export function RunCell({ run, open, onToggle }: { run: OpsRun; open: boolean; onToggle: () => void }) {
  const t = useOpsText();
  return (
    <div className="ops-run">
      {run.items.length ? (
        <button type="button" className="ops-toggle" aria-expanded={open} onClick={onToggle}
          aria-label={t(`${open ? "Hide" : "Show"} the ${run.items.length} items of ${run.title}`,
            `${run.items.length} Vorgänge von ${run.title} ${open ? "ausblenden" : "anzeigen"}`)}
          title={t(`${open ? "Hide" : "Show"} ${run.items.length} items`, `${run.items.length} Vorgänge ${open ? "ausblenden" : "anzeigen"}`)} data-testid="ops-toggle">
          <svg viewBox="0 0 24 24" aria-hidden="true" className={open ? "is-open" : undefined}><path d="m9 6 6 6-6 6" /></svg>
        </button>
      ) : <span className="ops-toggle ops-toggle--none" aria-hidden="true" />}
      <span className="ops-two-lines">
        <span className="ops-strong">{run.title}</span>
        <span className="ops-muted">{runMeta(run) || t("No Workspace", "Kein Workspace")}</span>
      </span>
    </div>
  );
}

export function ItemCell({ item }: { item: OpsItem }) {
  return (
    <div className="ops-run ops-run--item">
      <span className="ops-two-lines">
        <span>{item.title}</span>
        <span className="ops-muted">{itemMeta(item)}</span>
      </span>
    </div>
  );
}

export function WhereCell({ row, devices }: { row: Row; devices: OpsDevice[] }) {
  if (row.kind === "item") {
    const detail = itemWhereText(row.item);
    return detail ? <span title={detail}>{detail}</span> : null;
  }
  const where = whereText(row.run.where, devices);
  // No stored target (where: null): the cell stays empty, it is not an error.
  if (!where.place) return null;
  return (
    <span className="ops-two-lines" title={[where.place, where.detail].filter(Boolean).join(" · ")}>
      <span>{where.place}</span>
      {where.detail ? <span className="ops-muted">{where.detail}</span> : null}
    </span>
  );
}

export function CostCell({ run }: { run: OpsRun }) {
  const t = useOpsText();
  const api = costText(run.costUsd);
  return (
    <span className="ops-cost">
      {api ? <span title={t("API cost", "API-Kosten")}>{api}</span> : <Muted text={t("Not known", "Unbekannt")} />}
      {hasSeat(run.seat) ? <span className="ops-muted" title={seatSentence(run.seat)} data-testid="ops-seat">{seatShort(run.seat)}</span> : null}
    </span>
  );
}
