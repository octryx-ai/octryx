// The Source, When and Preview panes of the intake setup drawer (§3.2). Each edits one part of the draft through
// `update`; nothing here talks to the server.
import { ConnectorBrandIcon } from "../../../features/connectors/ConnectorBrandIcon";
import { previewFacts } from "../../../features/work/intake/workIntakeDraft";
import type { IntakeDiscovery, IntakeDraft } from "../../../features/work/intake/workIntakeDraft";
import { useFlowText } from "../flows/flowText";
import { providerWork } from "../../providers/installedWork";
import { automationText } from "./intakeRunText";
import { Choices, IntakeMore } from "./intakeParts";
import { scheduleChoices } from "./intakeText";
import type { PreviewResult, SetupConnection } from "./useIntakeSetup";
import { connectionLabel, scheduleLabel } from "./workIntakeModel";

type Update = (patch: Partial<IntakeDraft>) => void;

export function SourceStep({ draft, connections, update, onOpenConnectors }: {
  draft: IntakeDraft; connections: SetupConnection[]; update: Update; onOpenConnectors: () => void;
}) {
  const { locale, t } = useFlowText();
  const pick = t("Pick one of this Workspace's connections.", "Wähle eine Verbindung dieses Workspace.");
  const hintOf = (connection: SetupConnection) => [
    connection.inKnowledge ? t("used by Knowledge", "von Wissen verwendet") : "",
    connection.hasIntake ? t("has an intake", "hat einen Eingang") : "",
  ].filter(Boolean).join(" · ") || connection.label;
  return (
    <>
      <p className="admin-panel__hint">{pick}</p>
      {connections.length ? (
        <Choices label={pick} columns={2} items={connections.map((connection) => ({
          key: `${connection.kind}:${connection.id}`,
          title: `${connection.label} – ${connectionLabel(connection, locale)}`,
          hint: hintOf(connection),
          icon: <ConnectorBrandIcon kind={connection.kind} label={connection.label} />,
          selected: draft.source_type === connection.kind && draft.connection_id === connection.id,
          onPick: () => update({ source_type: connection.kind, connection_id: connection.id }),
        }))} />
      ) : (
        <p className="admin-panel__hint">{t("This Workspace has no work source connection yet.",
          "Dieser Workspace hat noch keine Verbindung zu einer Arbeitsquelle.")}</p>
      )}
      <p className="work-intake__muted">{t("Missing a connection?", "Fehlt eine Verbindung?")}{" "}
        <button type="button" className="work-link" onClick={onOpenConnectors}>
          {t("Add it in Workspace → Connectors", "Unter Workspace → Verbindungen hinzufügen")}
        </button></p>
    </>
  );
}

export function WhenStep({ draft, update }: { draft: IntakeDraft; update: Update }) {
  const { locale, t } = useFlowText();
  const setCron = (cron: string) => update({ schedule: cron.trim() ? { preset: "custom", cron } : { preset: "manual", cron: null } });
  return (
    <>
      <Choices label={t("When the intake runs", "Wann der Eingang läuft")} items={scheduleChoices(locale).map((choice) => ({
        key: choice.preset, title: choice.title, hint: choice.hint, selected: draft.schedule.preset === choice.preset,
        onPick: () => update({ schedule: { preset: choice.preset, cron: null } }) }))} />
      <IntakeMore title={t("Advanced: custom cron", "Erweitert: eigener Cron-Ausdruck")} suggested={draft.schedule.preset === "custom"}>
        <label className="admin-panel__field"><span>Cron</span>
          <input className="work-mono" value={draft.schedule.cron ?? ""} aria-label="Cron" onChange={(event) => setCron(event.target.value)} /></label>
      </IntakeMore>
    </>
  );
}

export function PreviewStep({ draft, preview, found }: { draft: IntakeDraft; preview: PreviewResult | null; found: IntakeDiscovery | null }) {
  const { locale, t } = useFlowText();
  if (!preview) return <p className="admin-panel__hint" role="status">{t("Running the preview…", "Vorschau läuft…")}</p>;
  const Preview = providerWork.find((pack) => pack.key === draft.source_type)?.intake?.Preview;
  const facts = previewFacts(preview.summary);
  const automation = automationText(preview.summary, locale);
  const stateOf = (key: unknown) => found?.work_states?.find((state) => state.key === key)?.label ?? String(key ?? "–");
  const show = (value: number | null) => (value === null ? "–" : String(value));
  const outside = preview.summary.filtered_outside_allowlist === true ? t(facts.outside, "einige, ausgelassen") : facts.outside;
  const [key, title, status, becomes] = [t("Key", "Schlüssel"), t("Title", "Titel"), t("Status", "Status"), t("Becomes", "Wird zu")];
  return (
    <>
      <div className="work-intake__kv" data-testid="intake-preview-facts">
        <div><b>{t("Would import", "Würde importieren")}</b>{show(facts.wouldImport)}</div>
        <div><b>{t("Already in Work", "Bereits in Arbeit")}</b>{show(facts.already)}</div>
        {Preview ? <Preview facts={facts} summary={preview.summary} /> : null}
        <div><b>{t("Outside connection scope", "Außerhalb der Verbindung")}</b>{outside}</div>
        {automation ? <div><b>{t("Automation label", "Automations-Label")}</b>{automation}</div> : null}
      </div>
      <table className="admin-panel__table work-cards">
        <thead><tr><th>{key}</th><th>{title}</th><th>{status}</th><th>{becomes}</th></tr></thead>
        <tbody>
          {preview.items.map((item) => (
            <tr key={String(item.source_key)}>
              <td data-label={key} className="work-mono">{String(item.source_key ?? "")}</td>
              <td data-label={title}>{String(item.title ?? "")}</td>
              <td data-label={status}>{String(item.source_status ?? "–")}</td>
              <td data-label={becomes}>{stateOf(item.work_state)}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <EnableNote draft={draft} />
    </>
  );
}

function EnableNote({ draft }: { draft: IntakeDraft }) {
  const { locale, t } = useFlowText();
  const nothing = t("Preview only; nothing was written.", "Nur Vorschau; es wurde nichts geschrieben.");
  if (draft.is_active) return <p className="work-intake__muted">{nothing}</p>;
  const label = scheduleLabel(draft.schedule, locale);
  const repeats = draft.schedule.preset === "manual" ? "" : t(` and then ${label.toLowerCase()}`, `, danach: ${label}`);
  return (
    <p className="work-intake__muted">{nothing} {t(`Enable starts the first run now${repeats}.`, `Aktivieren startet jetzt den ersten Lauf${repeats}.`)}</p>
  );
}
