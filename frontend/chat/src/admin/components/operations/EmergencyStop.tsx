import { useOpsText, currentText } from "../observability/opsText";
import { useEffect, useId, useState } from "react";

import { DataTable, type DataTableColumn } from "../../../layout/DataTable";
import { EmptyLine } from "../../../layout/EmptyLine";
import { SidePanel } from "../../../layout/SidePanel";
import { TimeText } from "../../../features/format/TimeText";
import { useConfirmAction, type ConfirmRequest } from "../../../features/confirm/useConfirmAction";
import {
  heldText,
  holdByText,
  PLATFORM_HOLD_TEXT,
  resumeOffer,
  resumeRefusalText,
  resumeResultText,
  type Hold,
} from "../../../features/securityControls/securityControlsModel";
import { emergencyStop, loadNewStartsHeld, loadStopHistory, loadStopPreview, resumeNewStarts } from "../../../features/operations/operationsApi";
import { previewSentence, stopCountText, type StopPreview, type StopPreviewJob, type StopPreviewRun, type StopRecord } from "../../../features/operations/operationsEmergencyStop";

const message = (error: unknown, fallback: string) => (error instanceof Error && error.message ? error.message : fallback);

export function EmergencyStopPanel({ label, workspaceId, onClose, onStopped }: {
  label: string; workspaceId: string; onClose: () => void; onStopped: (result: string) => void;
}) {
  const t = useOpsText();
  const [preview, setPreview] = useState<StopPreview | null>(null);
  const [loadError, setLoadError] = useState("");
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  // A platform stop holds every Workspace, so it needs its own explicit confirmation.
  const platform = !workspaceId;
  const [platformConfirmed, setPlatformConfirmed] = useState(false);
  const reasonId = useId();

  useEffect(() => {
    let current = true;
    loadStopPreview(workspaceId).then(
      (next) => { if (current) setPreview(next); },
      (failure) => { if (current) setLoadError(message(failure, currentText("What would stop could not be loaded.", "Die betroffenen Läufe und Geräteaufträge konnten nicht geladen werden."))); },
    );
    return () => { current = false; };
  }, [workspaceId]);

  const disabled = busy || !reason.trim() || (!preview && !loadError) || (platform && !platformConfirmed);
  const stop = async () => {
    if (disabled) return;
    setBusy(true);
    setError("");
    try {
      onStopped(await emergencyStop(workspaceId, reason));
    } catch (failure) {
      setError(message(failure, t("The stop failed.", "Der Notstopp ist fehlgeschlagen.")));
    } finally {
      setBusy(false);
    }
  };

  return (
    <SidePanel title={`${label}?`} subtitle={workspaceId ? t("Emergency stop for this Workspace", "Notstopp für diesen Workspace") : t("Emergency stop for every Workspace", "Notstopp für alle Workspaces")}
      onClose={() => { if (!busy) onClose(); }} testId="ops-stop-panel"
      footer={(
        <StopPanelFooter busy={busy} disabled={disabled}
          platform={platform} onClose={onClose} onStop={() => void stop()} />
      )}>
      <div className="ops-stop">
        <p className="ops-stop__lead">
          {t("Running runs pause and their device jobs stop now. A paused run keeps its work and can be continued from its own page; runs waiting for a person are left alone.", "Aktive Läufe pausieren, ihre Geräteaufträge stoppen sofort. Die Arbeit bleibt erhalten. Jeder pausierte Lauf kann auf seiner Seite fortgesetzt werden. Läufe, die auf eine Person warten, bleiben unverändert.")}
        </p>
        {platform ? <PlatformStopWarning busy={busy} confirmed={platformConfirmed} onConfirmed={setPlatformConfirmed} /> : null}
        <StopPreviewParts preview={preview} loadError={loadError} />
        <label className="ops-stop__field" htmlFor={reasonId}>
          <span>{t("Reason (required)", "Grund (erforderlich)")}</span>
          <textarea id={reasonId} className="ds-input ops-stop__reason" rows={3} value={reason} data-testid="ops-stop-reason"
            placeholder={t("Why you stop everything; it goes into the audit log.", "Warum wird alles angehalten? Der Grund steht später im Auditprotokoll.")} onChange={(event) => setReason(event.target.value)} />
        </label>
        {error ? <p className="ops-notice ops-notice--problem" role="alert" data-testid="ops-stop-error">{error}</p> : null}
      </div>
    </SidePanel>
  );
}

function StopPanelFooter({ busy, disabled, platform, onClose, onStop }: {
  busy: boolean; disabled: boolean; platform: boolean; onClose: () => void; onStop: () => void;
}) {
  const t = useOpsText();
  return (
    <>
      <button type="button" className="ds-btn" disabled={busy} onClick={onClose}>{t("Cancel", "Abbrechen")}</button>
      <button type="button" className="ds-btn ds-btn--danger" data-testid="ops-stop-confirm"
        disabled={disabled}
        onClick={onStop}>
        {busy ? t("Stopping…", "Wird angehalten…") : platform ? t("Stop the whole platform", "Gesamte Plattform stoppen") : t("Stop everything", "Alles stoppen")}
      </button>
    </>
  );
}

function PlatformStopWarning({ busy, confirmed, onConfirmed }: { busy: boolean; confirmed: boolean; onConfirmed: (next: boolean) => void }) {
  const t = useOpsText();
  return (
    <div className="ops-notice ops-notice--problem" data-testid="ops-stop-platform-warning">
      <p>
        <strong>{t("This stops the whole platform", "Dies stoppt die gesamte Plattform")}</strong>{t(", not just one Workspace: the runs you can see pause, every device job stops, also in private Workspaces you cannot see, and nothing new starts until an admin resumes.", ". Alle sichtbaren Läufe pausieren. Sämtliche Geräteaufträge stoppen, auch in privaten Workspaces, die du nicht sehen kannst. Neue Starts sind bis zur Freigabe durch einen Administrator gesperrt.")}
      </p>
      <label className="admin-panel__checkbox">
        <input type="checkbox" data-testid="ops-stop-platform-confirm" checked={confirmed}
          disabled={busy} onChange={(event) => onConfirmed(event.target.checked)} />
        <span>{t("Yes, stop the whole platform", "Ja, gesamte Plattform stoppen")}</span>
      </label>
    </div>
  );
}

function StopPreviewParts({ preview, loadError }: { preview: StopPreview | null; loadError: string }) {
  const t = useOpsText();
  const RUN_COLUMNS: DataTableColumn<StopPreviewRun>[] = [
    { key: "title", header: t("Run", "Lauf"), grow: true, render: (run) => run.title },
    { key: "workspace", header: "Workspace", nowrap: true, render: (run) => run.workspace },
  ];
  const JOB_COLUMNS: DataTableColumn<StopPreviewJob>[] = [
    { key: "folder", header: t("Folder", "Ordner"), grow: true, render: (job) => job.folder || t("Device job", "Geräteauftrag") },
    { key: "workspace", header: "Workspace", nowrap: true, render: (job) => job.workspace },
  ];
  return (
    <>
      {loadError ? <p className="ops-notice ops-notice--problem" role="alert">{loadError}</p> : null}
      {preview ? <p className="ops-stop__sum" data-testid="ops-stop-sum">{t(previewSentence(preview), preview.runs.length || preview.jobs.length
        ? `Sichtbare Läufe, die pausieren: ${preview.runs.length}. Geräteaufträge, die stoppen: ${preview.jobs.length}.`
        : "Derzeit läuft nichts für dich Sichtbares. Der Notstopp protokolliert den Grund und sperrt neue Starts.")}</p> : null}
      {preview?.runs.length ? (
        <section className="ops-stop__part" aria-label={t("Runs that pause", "Diese Läufe pausieren")}>
          <h3 className="ops-stop__title">{t("Runs that pause", "Diese Läufe pausieren")}</h3>
          <DataTable<StopPreviewRun> label={t("Runs that pause", "Diese Läufe pausieren")} testId="ops-stop-runs" rows={preview.runs} rowKey={(run) => run.id}
            columns={RUN_COLUMNS} />
        </section>
      ) : null}
      {preview?.jobs.length ? (
        <section className="ops-stop__part" aria-label={t("Device jobs that stop", "Diese Geräteaufträge stoppen")}>
          <h3 className="ops-stop__title">{t("Device jobs that stop", "Diese Geräteaufträge stoppen")}</h3>
          <DataTable<StopPreviewJob> label={t("Device jobs that stop", "Diese Geräteaufträge stoppen")} testId="ops-stop-jobs" rows={preview.jobs} rowKey={(job) => job.id}
            columns={JOB_COLUMNS} />
        </section>
      ) : null}
      {!preview && !loadError ? <p className="ops-muted">{t("Loading what would stop…", "Betroffene Läufe und Geräteaufträge werden geladen…")}</p> : null}
    </>
  );
}

export function StopHistory({ workspaceId, reloadKey }: { workspaceId: string; reloadKey: number }) {
  const t = useOpsText();
  const [open, setOpen] = useState(false);
  const [rows, setRows] = useState<StopRecord[] | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!open) return undefined;
    let current = true;
    setError("");
    loadStopHistory(workspaceId).then(
      (next) => { if (current) setRows(next); },
      (failure) => { if (current) setError(message(failure, currentText("The stops could not be loaded.", "Die Notstopps konnten nicht geladen werden."))); },
    );
    return () => { current = false; };
  }, [open, workspaceId, reloadKey]);

  return (
    <details className="ops-history" data-testid="ops-history" onToggle={(event) => setOpen((event.target as HTMLDetailsElement).open)}>
      <summary className="ops-history__summary">{t("Emergency stops", "Notstopps")}</summary>
      <div className="ops-history__body">
        {error ? <EmptyLine text={error} testId="ops-history-error" /> : (
          <DataTable<StopRecord> label={t("Emergency stops", "Notstopps")} testId="ops-history-table" loading={open && rows === null}
            loadingLabel={t("the emergency stops", "Notstopps")} rows={rows ?? []} rowKey={(row) => row.id}
            empty={{ text: t("No emergency stop yet.", "Bisher gab es keinen Notstopp.") }}
            columns={[
              { key: "at", header: t("When", "Zeitpunkt"), nowrap: true, render: (row) => <TimeText value={row.at} mode="recent" /> },
              { key: "by", header: t("Who", "Person"), nowrap: true, render: (row) => row.by },
              { key: "reason", header: t("Reason", "Grund"), grow: true, clip: "28rem", render: (row) => <span title={row.reason}>{row.reason}</span> },
              { key: "count", header: t("Stopped", "Angehalten"), nowrap: true, align: "end", render: (row) => t(stopCountText(row), `${row.runs} Läufe · ${row.jobs} Aufträge`) },
            ]} />
        )}
      </div>
    </details>
  );
}

// A Workspace view under a platform stop offers no resume: the server would answer 409.
export function HeldStarts({ workspaceId, workspaceName, reloadKey, isPlatformAdmin, onShowPlatform, onResumed }: {
  workspaceId: string; workspaceName: string; reloadKey: number; isPlatformAdmin: boolean;
  onShowPlatform: () => void; onResumed: (result: string) => void;
}) {
  const t = useOpsText();
  const [held, setHeld] = useState(false);
  const [hold, setHold] = useState<Hold | null>(null);
  const [checked, setChecked] = useState(0);
  const confirm = useConfirmAction();

  useEffect(() => {
    let current = true;
    loadNewStartsHeld(workspaceId).then(
      (next) => { if (current) { setHeld(next.held); setHold(next.hold); } },
      () => { if (current) { setHeld(false); setHold(null); } },
    );
    return () => { current = false; };
  }, [workspaceId, reloadKey, checked]);

  if (!held) return confirm.dialog;
  const where = workspaceName ? `in ${workspaceName}` : t("on the whole platform", "auf der gesamten Plattform");
  const offer = resumeOffer(hold, workspaceId, isPlatformAdmin);
  return (
    <>
      <div className="ops-held" role="status" data-testid="ops-held">
        <HoldFacts hold={hold} workspaceId={workspaceId} workspaceName={workspaceName} />
        {offer === "platform" ? (
          <button type="button" className="ds-btn ds-btn--sm" data-testid="ops-show-platform" onClick={onShowPlatform}>
            {t("Open the platform view", "Plattformansicht öffnen")}
          </button>
        ) : null}
        {offer === "resume" ? <button type="button" className="ds-btn ds-btn--sm" data-testid="ops-resume" onClick={() => confirm.ask(
          resumeConfirmation(where, workspaceId, workspaceName, onResumed, () => setChecked((n) => n + 1)))}>{t("Resume…", "Freigeben…")}</button> : null}
      </div>
      {confirm.dialog}
    </>
  );
}

function HoldFacts({ hold, workspaceId, workspaceName }: { hold: Hold | null; workspaceId: string; workspaceName: string }) {
  const t = useOpsText();
  return (
    <div className="ops-held__body">
      <p className="ops-held__text"><strong>{t("New starts are held.", "Neue Starts sind gesperrt.")}</strong> {t(heldText(hold?.scope === "platform" ? "" : workspaceName),
        `Der Notstopp sperrt neue Läufe ${hold?.scope === "platform" || !workspaceName ? "auf der gesamten Plattform" : `in ${workspaceName}`}. Zeitpläne und Webhooks warten auf die Freigabe.`)}</p>
      {hold ? (
        <p className="ops-held__who" data-testid="ops-held-who">
          {t(holdByText(hold, workspaceName),
            `Angehalten für ${hold.scope === "platform" ? "die gesamte Plattform" : workspaceName || "diesen Workspace"}${hold.by ? ` durch ${hold.by}` : ""}`)}
          {hold.at ? <>, <TimeText value={hold.at} mode="recent" /></> : null}
          {hold.reason ? <>: <span className="ops-held__reason">{hold.reason}</span></> : "."}
        </p>
      ) : null}
      {hold?.scope === "platform" && workspaceId ? (
        <p className="ops-held__who" data-testid="ops-held-platform">{t(PLATFORM_HOLD_TEXT, "Nur die Freigabe für die gesamte Plattform hebt diesen Notstopp auf.")}</p>
      ) : null}
    </div>
  );
}

function resumeConfirmation(where: string, workspaceId: string, workspaceName: string, onResumed: (result: string) => void,
  onDone: () => void): ConfirmRequest {
  return {
    title: currentText(`Resume new starts ${where}?`, `Neue Starts ${where} freigeben?`),
    body: <p className="ops-confirm">{currentText("Schedules and webhook Actions may start runs again. Runs the stop paused stay paused; continue each from its own page.", "Zeitpläne und Webhook-Aktionen dürfen wieder Läufe starten. Pausierte Läufe bleiben pausiert. Setze sie einzeln auf ihrer Seite fort.")}</p>,
    confirmLabel: currentText("Resume new starts", "Neue Starts freigeben"),
    tone: "neutral",
    field: { label: currentText("Reason", "Grund"), placeholder: currentText("Why new starts may run again; it goes into the audit log.", "Warum sind neue Starts wieder erlaubt? Der Grund steht später im Auditprotokoll."), required: true },
    run: async (reason) => {
      let result: unknown;
      try {
        result = await resumeNewStarts(workspaceId, reason);
      } catch (failure) {
        throw new Error(resumeRefusalText(failure));
      }
      onResumed(resumeResultText(result, workspaceName));
      onDone();
    },
    done: "",
  };
}
