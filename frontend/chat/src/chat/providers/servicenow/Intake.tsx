import { useFlowText } from "../../work/flows/flowText";
import { toggled } from "../../../features/work/intake/workIntakeDraft";
import { distinct, listOf } from "../../work/intake/intakeValues";
import { Chips, IntakeMore } from "../../work/intake/intakeParts";
import type { IntakeWhatProps, IntakePreviewProps } from "../workTypes";

export function ServiceNowWhat({ what, found, set }: IntakeWhatProps) {
  const { t } = useFlowText();
  const groups = distinct([...(found?.assignment_groups ?? []), ...listOf(what.assignment_groups)]);
  const states = distinct([...(found?.excluded_states ?? []), ...listOf(what.excluded_states)]);
  const [tables, assignment, skipped] = [t("Tables", "Tabellen"), t("Assignment groups", "Zuständige Gruppen"),
    t("Skip records in state", "Einträge in diesem Status überspringen")];
  const query = typeof what.sysparm_query === "string" ? what.sysparm_query : "";
  return (
    <>
      <div className="admin-panel__field"><span>{tables}</span></div>
      <Chips label={tables} values={found?.tables ?? ["incident", "change_request"]} selected={listOf(what.tables)}
        onToggle={(value) => set({ tables: toggled(listOf(what.tables), value) })} />
      <div className="admin-panel__field"><span>{assignment}</span></div>
      {groups.length ? <Chips label={assignment} values={groups} selected={listOf(what.assignment_groups)}
        onToggle={(value) => set({ assignment_groups: toggled(listOf(what.assignment_groups), value) })} />
        : <p className="work-intake__muted">{t("All groups the connection may read.", "Alle Gruppen, die die Verbindung lesen darf.")}</p>}
      <div className="admin-panel__field"><span>{skipped}</span></div>
      <Chips label={skipped} values={states} selected={listOf(what.excluded_states)}
        onToggle={(value) => set({ excluded_states: toggled(listOf(what.excluded_states), value) })} />
      <IntakeMore title={t("Advanced: encoded query", "Erweitert: Encoded Query")} suggested={Boolean(query)}>
        <label className="admin-panel__field"><span>{t("Encoded query", "Encoded Query")}</span>
          <input className="work-mono" value={query} onChange={(event) => set({ sysparm_query: event.target.value })} /></label>
      </IntakeMore>
    </>
  );
}

export function SkippedPreview({ facts }: IntakePreviewProps) {
  const { t } = useFlowText();
  return <div><b>{t("Skipped (closed)", "Übersprungen (geschlossen)")}</b>{facts.skipped ?? "–"}</div>;
}
