import { triageFlows } from "../../../providers/workSources";
// The editable type → follow-up workflow rows of the triage routing, and the buttons below them.
import { type StartableWorkflow } from "../../../features/workflowRun/workflowRunTypes";
import { useFlowText } from "../flows/flowText";
import { NO_FOLLOW_UP, type RouteRow } from "./triageRoutingModel";

type RowsProps = {
  rows: RouteRow[];
  workflows: StartableWorkflow[];
  readOnly: boolean;
  busy: boolean;
  setRows: (rows: RouteRow[]) => void;
};

function TriageRouteRow({ row, index, options, readOnly, busy, onChange, onRemove }: {
  row: RouteRow;
  index: number;
  options: StartableWorkflow[];
  readOnly: boolean;
  busy: boolean;
  onChange: (patch: Partial<RouteRow>) => void;
  onRemove: () => void;
}) {
  const { t } = useFlowText();
  return (
    <div>
      <input className="admin-panel__input" aria-label={t("Type", "Typ")} value={row.type} disabled={readOnly || busy} data-testid={`triage-route-type-${index}`}
        onChange={(event) => onChange({ type: event.target.value })} />
      <span className="work-intake__arrow">→</span>
      <select className="work-intake__route" aria-label={t(`Follow-up for ${row.type || "this type"}`, `Folgeschritt für ${row.type || "diesen Typ"}`)} value={row.workflowKey} disabled={readOnly || busy}
        data-testid={`triage-route-workflow-${index}`} onChange={(event) => onChange({ workflowKey: event.target.value })}>
        <option value={NO_FOLLOW_UP}>{t("No follow-up", "Kein Folgeschritt")}</option>
        {row.workflowKey && !options.some((workflow) => workflow.key === row.workflowKey)
          ? <option value={row.workflowKey}>{row.workflowKey} {t("(not published here)", "(hier nicht veröffentlicht)")}</option> : null}
        {options.map((workflow) => <option key={workflow.key} value={workflow.key}>{workflow.title}</option>)}
      </select>
      {readOnly ? <span /> : (
        <button type="button" className="work-badge work-badge--neutral" disabled={busy} onClick={onRemove}>
          {t("remove", "Entfernen")}
        </button>
      )}
    </div>
  );
}

export function TriageRoutingRows({ rows, workflows, readOnly, busy, setRows }: RowsProps) {
  const options = workflows.filter((workflow) => !triageFlows.includes(workflow.key));
  const change = (index: number, patch: Partial<RouteRow>) => setRows(rows.map((row, at) => (at === index ? { ...row, ...patch } : row)));
  return (
    <div className="work-intake__map" data-testid="triage-routing-rows">
      {rows.map((row, index) => (
        <TriageRouteRow key={index} row={row} index={index} options={options} readOnly={readOnly} busy={busy}
          onChange={(patch) => change(index, patch)} onRemove={() => setRows(rows.filter((_, at) => at !== index))} />
      ))}
    </div>
  );
}

export function TriageRoutingActions({ busy, invalid, onAdd, onSave }: {
  busy: boolean;
  invalid: boolean;
  onAdd: () => void;
  onSave: () => void;
}) {
  const { t } = useFlowText();
  return (
    <div>
      <button type="button" className="work-area__button" disabled={busy} onClick={onAdd}>
        {t("Add a type", "Typ hinzufügen")}
      </button>{" "}
      <button type="button" className="work-area__button is-active" disabled={busy || invalid} onClick={onSave}
        data-testid="triage-routing-save">
        {busy ? t("Saving…", "Wird gespeichert…") : t("Save triage routing", "Zuordnung speichern")}
      </button>
    </div>
  );
}
