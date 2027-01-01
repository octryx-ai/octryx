// How an intake treats what arrives: who may start and whether it writes back come first. The discovered mappings open
// on demand, and so do the settings that belong to the whole Workspace and are saved on their own.
import type { ReactNode } from "react";

import { neutralLabel } from "../../../features/work/syncNames";
import { providerWork } from "../../providers/installedWork";
import type { IntakeDiscovery, IntakeDraft } from "../../../features/work/intake/workIntakeDraft";
import { distinct } from "./intakeValues";
import { useFlowText } from "../flows/flowText";
import { IncidentAnalysisSettingsCard } from "../incident/IncidentAnalysisSettingsCard";
import { IntakeSyncField } from "./IntakeSyncField";
import { TriageRoutingSettingsCard } from "./TriageRoutingSettingsCard";
import { Choices, IntakeMore } from "./intakeParts";
import { automationChoices } from "./intakeText";

type How = IntakeDraft["how"];
type PartProps = { how: How; found: IntakeDiscovery | null; setHow: (patch: Partial<How>) => void };

// `sourceParts`: a source's own settings below the shared automation choice (Custom REST: mapping, write-back, dry run);
// they replace the discovered status table.
export function HowStep({ draft, found, workspaceId, update, sourceParts, workflowMode, syncError }: {
  draft: IntakeDraft; found: IntakeDiscovery | null; workspaceId: string; update: (patch: Partial<IntakeDraft>) => void;
  sourceParts?: ReactNode; workflowMode?: string | null; syncError?: string;
}) {
  const { locale, t } = useFlowText();
  const intake = providerWork.find((pack) => pack.key === draft.source_type)?.intake;
  if (!intake && !sourceParts) {
    return <p className="work-note">{t("New items arrive for review. Changes stay in Octryx.",
      "Neue Einträge kommen zur Prüfung in den Eingang. Änderungen bleiben in Octryx.")}</p>;
  }
  const how = draft.how;
  const setHow = (patch: Partial<How>) => update({ how: { ...how, ...patch } });
  const { Labels, Fields, analysisSettings } = intake ?? {};
  const arrives = t("When an item arrives", "Wenn ein Eintrag eintrifft");
  return (
    <>
      <div className="admin-panel__field"><span>{arrives}</span></div>
      <Choices label={arrives} items={automationChoices(locale).map((choice) => ({ key: choice.mode, title: choice.title, hint: choice.hint,
        selected: how.automation_mode === choice.mode, onPick: () => setHow({ automation_mode: choice.mode }) }))} />
      {Labels ? <Labels how={how} setHow={setHow} found={found} /> : null}
      <IntakeSyncField mode={how.sync_mode} workflowMode={workflowMode} workspaceId={workspaceId} error={syncError}
        onChange={(mode) => setHow({ sync_mode: mode })} />
      {Fields ? (
        <IntakeMore title={t("Fields from the connection", "Felder aus der Verbindung")} testId="intake-fields">
          <Fields how={how} found={found} setHow={setHow} />
        </IntakeMore>
      ) : null}
      {sourceParts ?? (
        <IntakeMore title={t(`${neutralLabel("source_status")} → Octryx state`, "Status in der Quelle → Octryx-Status")} testId="intake-statuses">
          <StatusMap how={how} found={found} setHow={setHow} />
        </IntakeMore>
      )}
      {workspaceId ? (
        <IntakeMore title={t("For the whole Workspace", "Für den ganzen Workspace")} testId="intake-workspace-settings">
          <p className="work-intake__muted">{t("These apply to every intake of this Workspace and are saved with their own button.",
            "Diese Einstellungen gelten für jeden Eingang dieses Workspace und werden mit ihrer eigenen Schaltfläche gespeichert.")}</p>
          {analysisSettings ? <IncidentAnalysisSettingsCard projectId={workspaceId} /> : null}
          <TriageRoutingSettingsCard projectId={workspaceId} />
        </IntakeMore>
      ) : null}
      {draft.is_active ? (
        <p className="work-note" data-testid="intake-saves-active">{t("This intake is on. Running the preview saves your changes, and its next run uses them.",
          "Dieser Eingang ist aktiv. Die Vorschau speichert deine Änderungen, und der nächste Lauf verwendet sie.")}</p>
      ) : null}
    </>
  );
}

function StatusMap({ how, found, setHow }: PartProps) {
  const { t } = useFlowText();
  const states = found?.work_states ?? [];
  const statuses = distinct([...(found?.statuses ?? []).map((entry) => entry.name), ...Object.keys(how.status_mapping)]);
  return (
    <div className="work-intake__map">
      {statuses.map((status) => (
        <div key={status}>
          <span>{status}</span><span className="work-intake__arrow" aria-hidden="true">→</span>
          <select aria-label={t(`Work state for ${status}`, `Arbeitsstatus für ${status}`)} value={how.status_mapping[status] ?? ""}
            onChange={(event) => setHow({ status_mapping: { ...how.status_mapping, [status]: event.target.value } })}>
            <option value="">{t("By its category", "Nach seiner Kategorie")}</option>
            {states.map((state) => <option key={state.key} value={state.key}>{state.label}</option>)}
          </select><span />
        </div>
      ))}
    </div>
  );
}
