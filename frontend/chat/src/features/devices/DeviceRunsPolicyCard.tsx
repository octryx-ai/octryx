import { useCallback, useEffect, useState } from "react";

import { text, useLocale, type Locale } from "../../i18n/index";
import { loadDeviceRunsPolicy, saveDeviceRunsPolicy, savePlatformDeviceRuns } from "./devicesApi";
import { minutes, readDeviceRunsPolicy, type DeviceRunsPolicy } from "./deviceRunsPolicyModel";
import "./devices.css";

// The Workspace setting "Run requests on members' own devices" (on by default) with its profile and time limits,
// the fixed owner-only approvals, and the platform switch. Edited in Settings → Workspace → Coding tools & devices;
// chat Agents → Policy shows it read-only with "Edit in Settings".
const TIMEOUTS = [120, 300, 900];
const JOB_MINUTES = [30, 60, 240];
const STALE_MINUTES = [5, 10, 30];

function Toggle({ on, label, disabled, onChange }: {
  on: boolean;
  label: string;
  disabled?: boolean;
  onChange: (next: boolean) => void;
}) {
  return (
    <span className={`toggle-switch ${on ? "toggle-switch--on" : ""}`} role="switch" aria-checked={on} aria-label={label}
      aria-disabled={disabled} tabIndex={disabled ? -1 : 0}
      onClick={() => { if (!disabled) onChange(!on); }}
      onKeyDown={(event) => {
        if (!disabled && (event.key === " " || event.key === "Enter")) {
          event.preventDefault();
          onChange(!on);
        }
      }} />
  );
}
type Save = (patch: Record<string, unknown>) => Promise<void>;

function DeviceRunsLimits({ policy, fieldsDisabled, save }: { policy: DeviceRunsPolicy; fieldsDisabled: boolean; save: Save }) {
  const locale = useLocale();
  return (
    <div className="device-grid2">
      <label className="admin-panel__field">
        <span>{text(locale, "Allowed profiles on devices", "Erlaubte Profile auf Geräten")}</span>
        <select disabled={fieldsDisabled} value={policy.allowedProfiles.includes("seat") ? "both" : "governed"}
          onChange={(event) => void save({ allowed_profiles: event.target.value === "both" ? ["governed", "seat"] : ["governed"] })}>
          <option value="governed">{text(locale, "governed only", "nur gesteuert")}</option>
          <option value="both">
            {text(locale, "governed and seat (seat only where the Workspace's seat rules allow it)",
              "gesteuert und Seat (Seat nur, wo die Seat-Regeln des Workspace es erlauben)")}
          </option>
        </select>
      </label>
      <label className="admin-panel__field">
        <span>{text(locale, "Approval timeout", "Zeitlimit für Freigaben")}</span>
        <select disabled={fieldsDisabled} value={policy.approvalTimeoutS}
          onChange={(event) => void save({ approval_timeout_s: Number(event.target.value) })}>
          {[...new Set([...TIMEOUTS, policy.approvalTimeoutS])].map((value) => (
            <option key={value} value={value}>{minutes(value, locale)} → {text(locale, "deny", "ablehnen")}</option>
          ))}
        </select>
      </label>
      <label className="admin-panel__field">
        <span>{text(locale, "Longest job", "Längster Auftrag")}</span>
        <select disabled={fieldsDisabled} value={policy.maxJobMinutes}
          onChange={(event) => void save({ max_job_minutes: Number(event.target.value) })}>
          {[...new Set([...JOB_MINUTES, policy.maxJobMinutes])].map((value) => (
            <option key={value} value={value}>{value} {text(locale, "minutes", "Minuten")}</option>
          ))}
        </select>
      </label>
      <label className="admin-panel__field">
        <span>{text(locale, "A turn without device events ends after", "Ein Schritt ohne Geräteereignisse endet nach")}</span>
        <select disabled={fieldsDisabled} value={policy.staleTurnMinutes}
          onChange={(event) => void save({ stale_turn_minutes: Number(event.target.value) })}>
          {[...new Set([...STALE_MINUTES, policy.staleTurnMinutes])].map((value) => (
            <option key={value} value={value}>{value} {text(locale, "minutes → interrupted", "Minuten → unterbrochen")}</option>
          ))}
        </select>
      </label>
    </div>
  );
}

function ClassificationSetting({ policy }: { policy: DeviceRunsPolicy }) {
  const locale = useLocale();
  const level = policy.classification;
  return (
    <div className="device-setting">
      <div><b>{text(locale, "Data classification and model routing", "Datenklassifizierung und Modell-Routing")}</b>
        <p>{level ? text(locale, `This Workspace is ${level}. `, `Dieser Workspace ist als ${level} klassifiziert. `) : ""}
          {policy.classificationAllows
            ? text(locale, "The classification matrix allows device runs; ", "Die Klassifizierungsmatrix erlaubt Geräteausführungen; ")
            : text(locale, "The classification matrix does not allow device runs; ", "Die Klassifizierungsmatrix erlaubt keine Geräteausführungen; ")}
          {text(locale,
            "every model call of a device job is still routed by the matrix's model rules, and seat only where the Workspace's seat rules allow it.",
            "jeder Modellaufruf eines Geräteauftrags wird weiterhin nach den Modellregeln der Matrix geleitet, und Seat ist nur möglich, wo die Seat-Regeln des Workspace es erlauben.")}</p></div>
      <span className={`work-badge ${policy.classificationAllows ? "work-badge--active" : "work-badge--danger"}`}>
        {policy.classificationAllows ? text(locale, "Allowed", "Erlaubt") : text(locale, "Not allowed", "Nicht erlaubt")}
      </span>
    </div>
  );
}

function DeviceRunsApprovals({ policy, fieldsDisabled, save }: { policy: DeviceRunsPolicy; fieldsDisabled: boolean; save: Save }) {
  const locale = useLocale();
  const chatApprovals = text(locale, "Chat approvals on own devices count as change confirmation",
    "Chat-Freigaben auf eigenen Geräten gelten als Änderungsbestätigung");
  return (
    <>
      <div className="device-setting">
        <div><b>{text(locale, "Who answers tool approvals", "Wer Werkzeugfreigaben beantwortet")}</b>
          <p>{text(locale, "The device owner, in the chat that started the job. Fixed — no delegation, no admin override.",
            "Wem das Gerät gehört, im Chat, der den Auftrag gestartet hat. Fest vorgegeben: keine Delegation, kein Übersteuern durch Admins.")}</p></div>
        <span className="work-badge work-badge--neutral">{text(locale, "Owner only", "Nur Eigentümer")}</span>
      </div>
      <div className="device-setting">
        <div><b>{text(locale, "Allow “Allow edits for this job”", "„Bearbeitungen für diesen Auftrag erlauben“ zulassen")}</b>
          <p>{text(locale,
            "Lets the owner approve file edits inside the job's folder once per job instead of per edit. Shell commands are always asked per command unless a Workspace rule allows them.",
            "Dateiänderungen im Ordner des Auftrags können einmal pro Auftrag statt pro Änderung freigegeben werden. Shell-Befehle werden immer einzeln angefragt, ausser eine Workspace-Regel erlaubt sie.")}</p></div>
        <Toggle on={policy.allowJobEditScope} disabled={fieldsDisabled}
          label={text(locale, "Allow edits for this job", "Bearbeitungen für diesen Auftrag erlauben")}
          onChange={(next) => void save({ allow_job_edit_scope: next })} />
      </div>
      <div className="device-setting">
        <div><b>{chatApprovals}</b>
          <p>{text(locale,
            "On the owner's own device, the owner's approval in the chat (Allow once / Allow edits for this job) confirms a change; every such write is audited with the owner as approver. Off: changes need a confirmed change workflow (workflow_catalog, then workflow_select), as in any governed session.",
            "Auf dem eigenen Gerät bestätigt die Freigabe im Chat (einmalig oder für diesen Auftrag) eine Änderung; jeder solche Schreibvorgang wird mit der freigebenden Person protokolliert. Aus: Änderungen brauchen einen bestätigten Änderungs-Workflow (workflow_catalog, dann workflow_select), wie in jeder gesteuerten Sitzung.")}</p></div>
        <Toggle on={policy.chatApprovalsConfirmChanges} label={chatApprovals}
          disabled={fieldsDisabled} onChange={(next) => void save({ chat_approvals_confirm_changes: next })} />
      </div>
      <ClassificationSetting policy={policy} />
      <details>
        <summary className="device-summary">{text(locale, "Generated Cedar (read-only)", "Generiertes Cedar (schreibgeschützt)")}</summary>
        <pre className="device-pre">{`// generated from these settings — edit them here, not in the policy editor\n${policy.cedarPreview}`}</pre>
      </details>
    </>
  );
}

function PlatformSwitches({ policy, isPlatformAdmin, readOnly, switchPlatform }: {
  policy: DeviceRunsPolicy;
  isPlatformAdmin: boolean;
  readOnly: boolean;
  switchPlatform: (enabled: boolean) => Promise<void>;
}) {
  const locale = useLocale();
  const heading = text(locale, "Platform switches", "Plattformschalter");
  const platformRuns = text(locale, "Device runs on this platform", "Geräteausführungen auf dieser Plattform");
  return (
    <section className="admin-panel__card" aria-label={heading}>
      <div className="admin-panel__section-header"><span>{heading}</span></div>
      <div className="device-setting">
        <div><b>{platformRuns}</b>
          <p>{text(locale, "Platform admin kill switch. Off stops every running device job within seconds.",
            "Notschalter für Plattform-Admins. „Aus“ stoppt jeden laufenden Geräteauftrag innert Sekunden.")}</p></div>
        <span className="device-row">
          <span className={`work-badge ${policy.platformEnabled ? "work-badge--active" : "work-badge--danger"}`}>
            {policy.platformEnabled ? text(locale, "Enabled", "Aktiviert") : text(locale, "Off", "Aus")}
          </span>
          {isPlatformAdmin && !readOnly ? (
            <Toggle on={policy.platformEnabled} label={platformRuns}
              onChange={(next) => void switchPlatform(next)} />
          ) : null}
        </span>
      </div>
      <div className="device-setting">
        <div><b>{text(locale, "Custom Cedar policies for run_on_device", "Eigene Cedar-Richtlinien für run_on_device")}</b>
          <p>{text(locale, "Can only block (forbid), for example no device runs outside office hours.",
            "Können nur blockieren (forbid), zum Beispiel keine Geräteausführungen ausserhalb der Bürozeiten.")}</p></div>
        <span className="work-badge work-badge--neutral">{text(locale, "Forbid only", "Nur verbieten")}</span>
      </div>
    </section>
  );
}

type Problem = "load" | "save" | "platform";

function problemText(problem: Problem, locale: Locale): string {
  if (problem === "load") {
    return text(locale, "The device-run policy could not be loaded.", "Die Richtlinie für Geräteausführungen konnte nicht geladen werden.");
  }
  if (problem === "save") return text(locale, "The change could not be saved.", "Die Änderung konnte nicht gespeichert werden.");
  return text(locale, "The platform switch could not be changed.", "Der Plattformschalter konnte nicht geändert werden.");
}

// The Workspace's device-run policy with its save and the platform switch; a failure is one problem line.
function useDeviceRunsPolicy(projectId: string) {
  const [policy, setPolicy] = useState<DeviceRunsPolicy | null>(null);
  const [problem, setProblem] = useState<Problem | null>(null);

  const load = useCallback(async () => {
    try {
      setPolicy(readDeviceRunsPolicy(await loadDeviceRunsPolicy(projectId)));
      setProblem(null);
    } catch {
      setProblem("load");
    }
  }, [projectId]);

  useEffect(() => {
    setPolicy(null);
    void load();
  }, [load]);

  const save = async (patch: Record<string, unknown>) => {
    try {
      setPolicy(readDeviceRunsPolicy(await saveDeviceRunsPolicy(projectId, patch)));
      setProblem(null);
    } catch {
      setProblem("save");
    }
  };

  const switchPlatform = async (enabled: boolean) => {
    try {
      await savePlatformDeviceRuns(enabled);
      await load();
    } catch {
      setProblem("platform");
    }
  };

  return { policy, problem, save, switchPlatform };
}

export function DeviceRunsPolicyCard({ projectId, isPlatformAdmin = false, readOnly = false, onEditInSettings }: {
  projectId: string;
  isPlatformAdmin?: boolean;
  readOnly?: boolean;
  onEditInSettings?: () => void;
}) {
  const locale = useLocale();
  const { policy, problem, save, switchPlatform } = useDeviceRunsPolicy(projectId);

  if (!policy) {
    return problem ? <p className="work-area__error" role="alert">{problemText(problem, locale)}</p> : null;
  }
  const editable = !readOnly && policy.canEdit && policy.policyValid;
  const fieldsDisabled = !editable || !policy.enabled;
  return (
    <>
      <section className="admin-panel__card" aria-label={text(locale, "Device runs", "Geräteausführungen")}>
        {problem ? <p className="work-area__error" role="alert">{problemText(problem, locale)}</p> : null}
        <DeviceRunsHeader policy={policy} editable={editable} save={save} />
        {readOnly && onEditInSettings ? (
          <p className="device-muted">
            <button type="button" className="admin-panel__action-btn" data-testid="device-runs-edit-in-settings" onClick={onEditInSettings}>
              {text(locale, "Edit in Settings", "In den Einstellungen bearbeiten")}
            </button>
          </p>
        ) : null}
        {!policy.policyValid ? (
          <p className="device-warn">
            {text(locale, "The Workspace's agent gateway policy is invalid, so device runs stay off.",
              "Die Agenten-Gateway-Richtlinie des Workspace ist ungültig, daher bleiben Geräteausführungen ausgeschaltet.")}
          </p>
        ) : null}
        <div className={`admin-panel__stack ${fieldsDisabled ? "device-fields--off" : ""}`}>
          <DeviceRunsLimits policy={policy} fieldsDisabled={fieldsDisabled} save={save} />
          <DeviceRunsApprovals policy={policy} fieldsDisabled={fieldsDisabled} save={save} />
        </div>
      </section>
      <PlatformSwitches policy={policy} isPlatformAdmin={isPlatformAdmin} readOnly={readOnly} switchPlatform={switchPlatform} />
    </>
  );
}

function DeviceRunsHeader({ policy, editable, save }: { policy: DeviceRunsPolicy; editable: boolean; save: Save }) {
  const locale = useLocale();
  const title = text(locale, "Run requests on members' own devices", "Anfragen auf eigenen Geräten der Mitglieder ausführen");
  return (
    <div className="device-between">
      <div>
        <div className="device-card-title">{title}</div>
        <div className="device-muted">
          {text(locale, "Members may send chat requests of this Workspace to their own connected octryx-claude devices. On by default.",
            "Mitglieder dürfen Chat-Anfragen dieses Workspace an ihre eigenen verbundenen octryx-claude-Geräte senden. Standardmässig ein.")}
        </div>
      </div>
      <div className="device-row">
        <span className={`work-badge ${policy.enabled ? "work-badge--active" : "work-badge--neutral"}`}>
          {policy.enabled ? text(locale, "On", "Ein") : text(locale, "Off", "Aus")}
        </span>
        <Toggle on={policy.enabled} label={title} disabled={!editable}
          onChange={(next) => void save({ enabled: next })} />
      </div>
    </div>
  );
}
