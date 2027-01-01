import { useState, type ReactNode } from "react";

import { AdminChannelTargetField } from "../navigation/AdminChannelTargetField";
import { text, useLocale } from "../../i18n/index";
import { FormSection } from "../../layout/FormSection";
import { SidePanel } from "../../layout/SidePanel";
import {
  ALERT_CHANNELS,
  PROBLEM_EVENT,
  channelInfo,
  type AlertChannel,
  type NotificationSubscription,
} from "./problemAlertsModel";
import { alertChannelText, alertProblemText, alertTargetText, problemEventText } from "./problemAlertsText";

// One alert subscription in the side panel: personal (the channel is given) or a Workspace's (Workspace, channel and
// the channel connection to send through). Shows the server's refusal verbatim at the bottom.

export type ProblemAlertDraft = {
  projectId: string | null;
  channel: AlertChannel;
  channelConfigId: number | null;
  target: string;
  active: boolean;
};

type Option = { id: string; name: string };
type Connection = { id: number | null; name: string; plugin_id: string };

type ProblemAlertFormProps = {
  title: string;
  primaryLabel: string;
  initial: NotificationSubscription | null;
  // Personal: the channel of the row; no Workspace and connection choice.
  fixedChannel?: AlertChannel;
  // A Workspace's alerts: the Workspaces and the configured channel connections to choose from.
  workspaces?: Option[];
  connections?: Connection[];
  onClose: () => void;
  // Resolves null when saved (the panel closes), else the message to show; "" when the server gave none.
  onSave: (draft: ProblemAlertDraft) => Promise<string | null>;
};

const asChannel = (value: string | undefined): AlertChannel => channelInfo(value ?? "")?.key ?? "email";

function AlertField({ id, label, children }: { id: string; label: string; children: ReactNode }) {
  return (
    <div className="admin-form-field admin-form-grid__full">
      <label className="admin-form-field__label" htmlFor={id}>{label}</label>
      {children}
    </div>
  );
}

function AlertFields({ draft, set, fixedChannel, workspaces, connections }: {
  draft: ProblemAlertDraft; set: (patch: Partial<ProblemAlertDraft>) => void;
} & Pick<ProblemAlertFormProps, "fixedChannel" | "workspaces" | "connections">) {
  const locale = useLocale();
  const info = channelInfo(draft.channel) ?? ALERT_CHANNELS[0];
  const connectionsHere = (connections ?? []).filter((item) => item.plugin_id === info.plugin && item.id != null);
  return (
    <div className="admin-form-grid">
      {workspaces ? (
        <AlertField id="problem-alert-workspace" label={text(locale, "Workspace", "Arbeitsbereich")}>
          <select id="problem-alert-workspace" value={draft.projectId ?? ""}
            onChange={(event) => set({ projectId: event.target.value || null })}>
            <option value="">{text(locale, "Select a Workspace", "Arbeitsbereich auswählen")}</option>
            {workspaces.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
          </select>
        </AlertField>
      ) : null}
      {fixedChannel ? null : (
        <AlertField id="problem-alert-channel" label={text(locale, "Channel", "Kanal")}>
          <select id="problem-alert-channel" value={draft.channel}
            onChange={(event) => set({ channel: asChannel(event.target.value), channelConfigId: null })}>
            {ALERT_CHANNELS.map((item) => <option key={item.key} value={item.key}>{alertChannelText(locale, item)}</option>)}
          </select>
        </AlertField>
      )}
      {connections ? (
        <AlertField id="problem-alert-connection" label={text(locale, "Send through", "Senden über")}>
          <select id="problem-alert-connection" value={draft.channelConfigId ?? ""}
            onChange={(event) => set({ channelConfigId: event.target.value ? Number(event.target.value) : null })}>
            <option value="">
              {text(locale, `Any active ${info.label} channel`, `Jeder aktive Kanal für ${alertChannelText(locale, info)}`)}
            </option>
            {connectionsHere.map((item) => <option key={item.id} value={item.id ?? ""}>{item.name}</option>)}
          </select>
        </AlertField>
      ) : null}
      {draft.channel === "teams" ? (
        <AdminChannelTargetField target={draft.target} setTarget={(target) => set({ target })} />
      ) : (
        <AlertField id="problem-alert-target" label={alertTargetText(locale, info)}>
          <input id="problem-alert-target" value={draft.target} placeholder={info.placeholder}
            type={draft.channel === "email" ? "email" : "text"} spellCheck={false} autoComplete="off"
            onChange={(event) => set({ target: event.target.value })} />
        </AlertField>
      )}
      {workspaces ? (
        <label className="alerts__check admin-form-grid__full">
          <input type="checkbox" checked={draft.active} onChange={(event) => set({ active: event.target.checked })} />
          <span>{text(locale, "Active", "Aktiv")}</span>
        </label>
      ) : null}
      <AlertEvent />
    </div>
  );
}

function AlertEvent() {
  const locale = useLocale();
  return (
    <div className="admin-form-field admin-form-grid__full">
      <span className="admin-form-field__label">{text(locale, "Event", "Ereignis")}</span>
      <span className="alerts__event">
        {problemEventText(locale)} <code className="alerts__key">{PROBLEM_EVENT}</code>
      </span>
    </div>
  );
}

export function ProblemAlertForm({
  title, primaryLabel, initial, fixedChannel, workspaces, connections, onClose, onSave,
}: ProblemAlertFormProps) {
  const locale = useLocale();
  const [draft, setDraft] = useState<ProblemAlertDraft>(() => ({
    projectId: initial?.project_id ?? (workspaces?.length === 1 ? workspaces[0].id : null),
    channel: fixedChannel ?? asChannel(initial?.channel_type),
    channelConfigId: initial?.channel_config_id ?? null,
    target: initial?.target ?? "",
    active: initial?.is_active ?? true,
  }));
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const set = (patch: Partial<ProblemAlertDraft>) => setDraft((current) => ({ ...current, ...patch }));
  const ready = draft.target.trim() !== "" && (!workspaces || Boolean(draft.projectId));

  const submit = async () => {
    setSaving(true);
    setError(null);
    const message = await onSave(draft);
    setSaving(false);
    if (message === null) onClose();
    else setError(message);
  };

  return (
    <SidePanel
      title={title}
      subtitle={problemEventText(locale)}
      onClose={onClose}
      testId="problem-alert-panel"
      footer={(
        <>
          <button type="button" className="admin-panel__action-btn" onClick={onClose}>{text(locale, "Cancel", "Abbrechen")}</button>
          <button type="button" className="admin-panel__action-btn admin-panel__action-btn--primary"
            onClick={() => void submit()} disabled={saving || !ready} data-testid="problem-alert-save">
            {saving ? text(locale, "Saving…", "Wird gespeichert…") : primaryLabel}
          </button>
        </>
      )}
    >
      <FormSection title={text(locale, "Where alerts go", "Wohin Benachrichtigungen gehen")}>
        <AlertFields draft={draft} set={set} fixedChannel={fixedChannel} workspaces={workspaces} connections={connections} />
      </FormSection>
      {error !== null ? (
        <div className="admin-panel__form-error" role="alert">{alertProblemText(locale, { detail: error || null })}</div>
      ) : null}
    </SidePanel>
  );
}
