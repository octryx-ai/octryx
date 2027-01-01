import { ConnectorBrandIcon } from "../../../features/connectors/ConnectorBrandIcon";
import type { IntakeSummary } from "../../../features/work/intake/workIntakeTypes";
import { useFlowText } from "../flows/flowText";
import type { WorkIntakeActions } from "./IntakeSources";
import { cardSyncText } from "./intakeText";
import {
  automationLabel, connectionLabel, lastRunLabel, problemIntakesFirst, scheduleLabel, sourceLabel, whatLabel,
} from "./workIntakeModel";
import { WorkIntakeRunHistory } from "./WorkIntakeRunHistory";

// The Workspace's intakes, those with a problem first.
export function IntakeList({ intakes, workspaceId, reloadKey, actions, isSaved, previewingId }: {
  intakes: IntakeSummary[];
  workspaceId: string;
  reloadKey: string;
  actions: WorkIntakeActions;
  isSaved: (intake: IntakeSummary) => boolean;
  previewingId: string | null;
}) {
  const { t } = useFlowText();
  return (
    <section className="admin-panel__card" id="work-intake-list">
      <div className="admin-panel__section-header">
        <span>{t("Intakes", "Eingänge")}</span>
        <button type="button" className="admin-panel__action-btn" onClick={() => actions.onSetUp("")}>{t("+ New intake", "+ Neuer Eingang")}</button>
      </div>
      {intakes.length ? problemIntakesFirst(intakes).map((intake) => (
        <IntakeCard key={intake.id} intake={intake} workspaceId={workspaceId} reloadKey={reloadKey} actions={actions}
          saved={isSaved(intake)} previewingId={previewingId} />
      )) : <p className="admin-panel__hint">{t("No intake yet. Set one up from a connected source above.", "Noch kein Eingang. Wähle oben eine verbundene Quelle aus.")}</p>}
    </section>
  );
}

function IntakeCard({ intake, workspaceId, reloadKey, actions, saved, previewingId }: {
  intake: IntakeSummary;
  saved: boolean;
  previewingId: string | null;
  workspaceId: string;
  reloadKey?: string | number;
  actions: WorkIntakeActions;
}) {
  const { locale, t } = useFlowText();
  const connection = connectionLabel(intake.connection, locale);
  const sync = cardSyncText(intake, locale);
  const failed = intake.last_run_status === "failed";
  return (
    <div className="work-detail__section work-intake__intake" data-testid="intake-card" data-saved={saved || undefined}>
      <div className="work-intake__between">
        <div className="work-intake__source">
          <ConnectorBrandIcon kind={intake.source_type} label={sourceLabel(intake.source_type)} />
          <div>
            <h2 className="work-intake__name">{intake.name}</h2>
            <div className="work-intake__sub">
              {t("via", "über")} {connection}
              {intake.connection.available ? null : (
                <> {t("(not available)", "(nicht verfügbar)")} <button type="button" className="work-link" onClick={actions.onOpenConnectors}>{t("Open connectors", "Verbindungen öffnen")}</button></>
              )}
            </div>
          </div>
        </div>
        <div className="work-intake__actions">
          {saved ? <span className="work-badge work-badge--running">{t("Just saved", "Gerade gespeichert")}</span> : null}
          <span className={`work-badge ${intake.is_active ? "work-badge--active" : "work-badge--neutral"}`}>
            {intake.is_active ? t("enabled", "aktiv") : t("off", "aus")}
          </span>
          <button type="button" className="admin-panel__action-btn" aria-disabled={previewingId !== null || undefined} onClick={() => actions.onPreview(intake)}>
            {previewingId === intake.id ? t("Previewing…", "Vorschau läuft…") : t("Preview", "Vorschau")}
          </button>
          <button type="button" className="admin-panel__action-btn" onClick={() => actions.onEdit(intake)}>{t("Edit", "Bearbeiten")}</button>
        </div>
      </div>
      <div className="work-intake__kv">
        <div><b>{t("What", "Was")}</b>{whatLabel(intake, locale)}</div>
        <div><b>{t("When", "Wann")}</b>{scheduleLabel(intake.schedule, locale)}</div>
        <div><b>{t("How", "Wie")}</b>{automationLabel(intake, locale)}</div>
        <div data-testid="intake-card-sync"><b>{t("Sync", "Abgleich")}</b>{sync.text}{sync.own ? <span className="work-intake__muted">{t("Set for this source", "Für diese Quelle festgelegt")}</span> : null}</div>
        <div><b>{t("Connection", "Verbindung")}</b>{connection}</div>
        <div className={failed ? "work-intake__failed" : undefined}><b>{t("Last run", "Letzter Lauf")}</b>{lastRunLabel(intake, locale)}</div>
      </div>
      <h3>{t("Run history", "Laufverlauf")}</h3>
      <WorkIntakeRunHistory workspaceId={workspaceId} intakeId={intake.id} source={sourceLabel(intake.source_type)} reloadKey={reloadKey} />
    </div>
  );
}
