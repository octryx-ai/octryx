import { useEffect, useState } from "react";

import { hasConnector } from "../../../features/connectors/connectorPresence";
import { useInstalledConnectors, type InstalledConnectorsState } from "../../../features/connectors/installedConnectors";
import { InstalledConnectorsNotice } from "../../../features/connectors/InstalledConnectorsNotice";
import { text, useLocale, type Locale } from "../../../i18n/index";
import { loadAnalysisSettings, saveAnalysisSettings } from "./incidentApi";
import {
  MAX_OUTPUT_TOKENS_MAX,
  MAX_OUTPUT_TOKENS_MIN,
  analysisSettingsError,
  analysisSettingsPayload,
  analysisSettingsRequestError,
  readAnalysisSettings,
} from "./incidentSettingsModel";
import type { AnalysisRunner, AnalysisSettings } from "./incidentSettingsModel";
import { providerWork } from "../../providers/installedWork";

type Say = (locale: Locale) => string;
type Message = { ok: boolean; say: Say };
type Translate = (english: string, german: string) => string;
type FieldsProps = { settings: AnalysisSettings; say: Translate; update: (patch: Partial<AnalysisSettings>) => void };

const RUNNERS: { value: AnalysisRunner; english: string; german: string }[] = [
  {
    value: "governed",
    english: "Governed (platform models, this Workspace's model policy)",
    german: "Governed (Modelle der Plattform, Modellrichtlinie dieses Workspace)",
  },
  {
    value: "seat",
    english: "Seat (each user's own Claude subscription: run `octryx-claude analyze <KEY>`; the server never starts analyses, automatic analysis is off)",
    german: "Seat (eigenes Claude-Abo der Benutzer: `octryx-claude analyze <KEY>` ausführen; der Server startet keine Analysen, die automatische Analyse ist aus)",
  },
];

function useAnalysisSettings(projectId: string) {
  const [settings, setSettings] = useState<AnalysisSettings | null>(null);
  const [problem, setProblem] = useState<{ say: Say } | null>(null);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<Message | null>(null);

  useEffect(() => {
    let current = true;
    setSettings(null); setProblem(null); setMessage(null);
    loadAnalysisSettings(projectId).then((payload) => {
      if (!current) return;
      const read = readAnalysisSettings(payload);
      if (read) setSettings(read);
      else setProblem({ say: (now) => text(now, "The server's answer was not the analysis settings.", "Die Antwort des Servers enthielt keine Analyse-Einstellungen.") });
    }).catch((error) => { if (current) setProblem({ say: (now) => analysisSettingsRequestError(error, "load", now) }); });
    return () => { current = false; };
  }, [projectId]);

  const update = (patch: Partial<AnalysisSettings>) => {
    if (settings) setSettings({ ...settings, ...patch });
    setMessage(null);
  };
  // The save button is disabled while the settings are invalid.
  const save = async () => {
    if (!settings) return;
    setBusy(true);
    setMessage(null);
    try {
      await saveAnalysisSettings(projectId, analysisSettingsPayload(settings));
      setMessage({ ok: true, say: (now) => text(now, "Saved the analysis settings.", "Die Analyse-Einstellungen wurden gespeichert.") });
    } catch (failure) {
      setMessage({ ok: false, say: (now) => analysisSettingsRequestError(failure, "save", now) });
    } finally {
      setBusy(false);
    }
  };
  return { settings, problem, busy, message, update, save };
}

function AnalysisIntro({ settings, say }: Omit<FieldsProps, "update">) {
  const cap = settings.maxCostUsd === null ? "" : `$${settings.maxCostUsd.toFixed(2)}`;
  return (
    <>
      <header className="work-config__header">
        <div>
          <div className="work-area__eyebrow">{say("Incident analysis", "Incident-Analyse")}</div>
          <h2>{say("Automatic analysis and reporter questions", "Automatische Analyse und Rückfragen")}</h2>
        </div>
      </header>
      <p className="work-detail__empty">
        {say(`An analysis runs through the governed model route with this Workspace's model policy and data classification${cap ? `, capped at ${cap} per run` : ""}. It is written as a note by an agent and never changes an item by itself.`,
          `Eine Analyse läuft über die geregelte Modellroute mit der Modellrichtlinie und Datenklassifizierung dieses Workspace${cap ? `, begrenzt auf ${cap} pro Lauf` : ""}. Ein Agent schreibt sie als Notiz; sie ändert nie von selbst einen Vorgang.`)}
      </p>
    </>
  );
}

function RunnerFields({ settings, say, update }: FieldsProps) {
  const readOnly = !settings.canEdit;
  const tokensLabel = say("Max output tokens per request", "Maximale Ausgabe-Tokens pro Anfrage");
  return (
    <>
      <fieldset className="work-detail__stack" disabled={readOnly} data-testid="analysis-runner">
        <legend className="work-area__eyebrow">Runner</legend>
        {RUNNERS.map((runner) => (
          <label key={runner.value} className="incident-settings__row">
            <input type="radio" name="analysis-runner" value={runner.value} checked={settings.runner === runner.value}
              data-testid={`analysis-runner-${runner.value}`} onChange={() => update({ runner: runner.value })} />
            {say(runner.english, runner.german)}
          </label>
        ))}
      </fieldset>
      <label className="incident-settings__row">
        {tokensLabel}
        <input value={settings.maxOutputTokens} disabled={readOnly} inputMode="numeric" aria-label={tokensLabel}
          data-testid="analysis-max-output-tokens" onChange={(event) => update({ maxOutputTokens: event.target.value })} />
        <span>({MAX_OUTPUT_TOKENS_MIN}–{MAX_OUTPUT_TOKENS_MAX})</span>
      </label>
    </>
  );
}

function RunnerNotices({ settings, say }: Omit<FieldsProps, "update">) {
  const seat = settings.runner === "seat";
  return (
    <>
      {seat ? (
        <p className="work-area__notice" role="note" data-testid="analysis-settings-seat">
          {say("Seat runner: automatic analysis does not run (the server ignores the options below until the runner is Governed). Each user runs ",
            "Runner Seat: Die automatische Analyse läuft nicht (der Server ignoriert die Optionen unten, bis der Runner Governed ist). Ausgeführt wird sie mit ")}
          <code>octryx-claude analyze &lt;KEY&gt;</code>
          {say(" in their own seat session.", " in der eigenen Seat-Sitzung.")}
        </p>
      ) : null}
      {!settings.modelPolicy && !seat ? (
        <p className="work-area__notice" role="note" data-testid="analysis-settings-no-policy">
          {say("No model policy is set for the analysis in this Workspace: every analysis needs configuration until a Workspace admin sets one. There is no implicit model.",
            "Für die Analyse ist in diesem Workspace keine Modellrichtlinie festgelegt: Jede Analyse muss erst konfiguriert werden, bis ein Workspace-Admin eine festlegt. Es gibt kein stillschweigend gewähltes Modell.")}
        </p>
      ) : null}
    </>
  );
}

// The options of the installed connectors only. A stored option of another connector is not shown and is saved unchanged.
function AutomationFields(props: FieldsProps & { installed: InstalledConnectorsState }) {
  const { settings, say, installed } = props;
  const notWithSeat = settings.runner === "seat" ? say(" (not with the Seat runner)", " (nicht mit dem Runner Seat)") : "";
  return (
    <>
      <InstalledConnectorsNotice installed={installed} />
      {providerWork.map(({ key, Automation }) => hasConnector(installed, key)
        ? <Automation key={key} {...props} notWithSeat={notWithSeat} /> : null)}
    </>
  );
}

function SaveSettings({ settings, say, busy, onSave }: Omit<FieldsProps, "update"> & { busy: boolean; onSave: () => void }) {
  const error = analysisSettingsError(settings, useLocale());
  return (
    <>
      {error ? <p className="work-area__error" role="alert" data-testid="analysis-settings-invalid">{error}</p> : null}
      {!settings.canEdit ? (
        <p className="work-detail__empty" data-testid="analysis-settings-readonly">
          {say("Read-only: Workspace admins and owners change these settings.", "Nur lesbar: Admins und Owner des Workspace ändern diese Einstellungen.")}
        </p>
      ) : (
        <div>
          <button type="button" className="work-area__button is-active" disabled={busy || Boolean(error)} onClick={onSave}
            data-testid="analysis-settings-save">
            {busy ? say("Saving…", "Wird gespeichert…") : say("Save analysis settings", "Analyse-Einstellungen speichern")}
          </button>
        </div>
      )}
    </>
  );
}

// Automatic incident analysis and source questions to the reporter for one Workspace (B/D). Both are opt-in:
// auto-analysis is off by default (at most one per item per 24 h, never for closed items), and questions are only
// posted where the source workflow writes back (execute mode and its mapping). The runner says who runs an analysis: the
// server (governed) or each user in their own seat session; with `seat` the server never starts one.
export function IncidentAnalysisSettingsCard({ projectId }: { projectId: string }) {
  const locale = useLocale();
  const say: Translate = (english, german) => text(locale, english, german);
  const { settings, problem, busy, message, update, save } = useAnalysisSettings(projectId);
  const installed = useInstalledConnectors(settings !== null);

  if (problem) return <p className="work-area__error" role="alert" data-testid="analysis-settings-error">{problem.say(locale)}</p>;
  if (!settings) return <p className="work-detail__empty" role="status">{say("Loading the analysis settings…", "Analyse-Einstellungen werden geladen…")}</p>;

  return (
    <section className="work-config__section incident-settings" aria-label={say("Incident analysis", "Incident-Analyse")} data-testid="analysis-settings">
      <AnalysisIntro settings={settings} say={say} />
      <RunnerFields settings={settings} say={say} update={update} />
      <RunnerNotices settings={settings} say={say} />
      <AutomationFields settings={settings} say={say} update={update} installed={installed} />
      <SaveSettings settings={settings} say={say} busy={busy} onSave={() => void save()} />
      {message ? <p className={message.ok ? "work-area__notice" : "work-area__error"} role={message.ok ? "status" : "alert"} data-testid="analysis-settings-message">{message.say(locale)}</p> : null}
    </section>
  );
}
