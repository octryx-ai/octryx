import { useId, type Dispatch, type SetStateAction } from "react";
import { text, useLocale } from "../../i18n/index";
import { SidePanel } from "../../layout/SidePanel";
import { AdminChannelConfigFields } from "./AdminChannelConfigFields";
import { hasConfigForm, parseConfigJson } from "./channelConfigJson";
import type { AdminChannelRow, ProjectOptionRow } from "./channelTypes";

type AdminChannelConfigModalProps = {
  channel: AdminChannelRow | null;
  onClose: () => void;
  projects: ProjectOptionRow[];
  channelFormName: string;
  setChannelFormName: (value: string) => void;
  channelFormProjectId: string;
  setChannelFormProjectId: (value: string) => void;
  channelFormEnabled: boolean;
  setChannelFormEnabled: Dispatch<SetStateAction<boolean>>;
  channelShowRawJson: boolean;
  setChannelShowRawJson: Dispatch<SetStateAction<boolean>>;
  channelConfigJson: string;
  setChannelConfigJson: (value: string) => void;
  channelFormValues: Record<string, unknown>;
  setChannelFormValues: Dispatch<SetStateAction<Record<string, unknown>>>;
  channelFormError: string | null;
  setChannelFormError: (value: string | null) => void;
  channelFormLoading: boolean;
  onSave: () => Promise<void> | void;
};

type PartProps = { props: AdminChannelConfigModalProps; channel: AdminChannelRow };

export function AdminChannelConfigModal(props: AdminChannelConfigModalProps) {
  const { channel, onClose, channelFormError, channelFormLoading, onSave } = props;
  const locale = useLocale();
  if (!channel) {
    return null;
  }

  // Adding or configuring a channel happens in the one side panel over the list: labelled
  // fields, Cancel and the primary action at the bottom right.
  return (
    <SidePanel
      title={channel.id == null
        ? text(locale, `Add ${channel.name}`, `${channel.name} hinzufügen`)
        : text(locale, `Configure ${channel.name}`, `${channel.name} konfigurieren`)}
      subtitle={text(locale, "Channel", "Kanal")}
      onClose={onClose}
      testId="channel-config-panel"
      footer={(
        <>
          <button
            type="button"
            className="admin-panel__action-btn"
            onClick={onClose}
          >
            {text(locale, "Cancel", "Abbrechen")}
          </button>
          <button
            type="button"
            className="admin-panel__action-btn admin-panel__action-btn--primary"
            disabled={channelFormLoading}
            onClick={onSave}
          >
            {channelFormLoading ? text(locale, "Saving…", "Wird gespeichert…") : text(locale, "Save and apply", "Speichern und anwenden")}
          </button>
        </>
      )}
    >
          <div className="admin-modal__stack">
            <ChannelBasics props={props} channel={channel} />

            <ChannelConfiguration props={props} channel={channel} />

            {channelFormError ? (
              <div className="admin-panel__error" role="alert">{channelFormError}</div>
            ) : null}
          </div>
    </SidePanel>
  );
}

function ChannelBasics({ props, channel }: PartProps) {
  const {
    projects, channelFormName, setChannelFormName, channelFormProjectId, setChannelFormProjectId, channelFormEnabled,
    setChannelFormEnabled,
  } = props;
  const locale = useLocale();
  const id = useId();
  return (
    <>
    <div className="admin-form-field">
      <label htmlFor={id + "-name"} className="admin-form-field__label">{text(locale, "Channel name", "Kanalname")}</label>
      <input
        type="text"
        className="admin-panel__form-input"
        id={id + "-name"} value={channelFormName}
        onChange={(event) => setChannelFormName(event.target.value)}
      />
    </div>

    <div className="admin-form-field">
      <label htmlFor={id + "-workspace"} className="admin-form-field__label">{text(locale, "Workspace", "Arbeitsbereich")}</label>
      <select
        className="admin-panel__form-input"
        id={id + "-workspace"} value={channelFormProjectId}
        onChange={(event) =>
          setChannelFormProjectId(event.target.value)
        }
      >
        <option value="">{text(locale, "No Workspace binding", "Keinem Arbeitsbereich zugeordnet")}</option>
        {projects.map((project) => (
          <option key={project.id} value={project.id}>
            {project.name}
          </option>
        ))}
      </select>
    </div>

    {channel.webhook_url ? (
      <div className="admin-form-field">
        <label htmlFor={id + "-webhook"} className="admin-form-field__label">{text(locale, "Webhook URL", "Webhook-URL")}</label>
        <input
          type="text"
          className="admin-panel__form-input"
          id={id + "-webhook"} value={channel.webhook_url}
          readOnly
        />
      </div>
    ) : null}

    <ChannelEnableSwitch enabled={channelFormEnabled} setEnabled={setChannelFormEnabled} />
    </>
  );
}

// The raw JSON view writes the form values back when it closes; invalid JSON keeps it open with the typed text and says
// why. The form view writes its values out.
function toggleRawJson(props: AdminChannelConfigModalProps) {
  const {
    channelShowRawJson, setChannelConfigJson, channelFormValues, setChannelFormValues, channelConfigJson, setChannelShowRawJson,
    setChannelFormError,
  } = props;
  if (!channelShowRawJson) {
    setChannelConfigJson(
      JSON.stringify(channelFormValues, null, 2),
    );
  } else {
    try {
      setChannelFormValues(parseConfigJson(channelConfigJson));
    } catch (err) {
      setChannelFormError((err as Error).message);
      return;
    }
    setChannelFormError(null);
  }
  setChannelShowRawJson((value) => !value);
}

function ChannelConfiguration({ props, channel }: PartProps) {
  const { channelShowRawJson, channelConfigJson, setChannelConfigJson, channelFormValues, setChannelFormValues } = props;
  const locale = useLocale();
  return (
    <>
    <div
      className="admin-panel__section-header"
      style={{ marginBottom: "0.1rem" }}
    >
      <span className="admin-panel__form-label" style={{ margin: 0 }}>
        {text(locale, "Configuration", "Konfiguration")}
      </span>
      {hasConfigForm(channel) ? (
        <button
          type="button"
          className="admin-panel__action-btn"
          style={{ fontSize: "var(--ds-text-xs)", padding: "0.2rem 0.6rem" }}
          onClick={() => toggleRawJson(props)}
        >
          {channelShowRawJson ? text(locale, "Show form", "Formular anzeigen") : text(locale, "Show raw JSON", "JSON anzeigen")}
        </button>
      ) : null}
    </div>

    {channelShowRawJson ? (
      <textarea aria-label={text(locale, "Configuration JSON", "Konfiguration als JSON")}
        className="admin-panel__form-input"
        rows={14}
        value={channelConfigJson}
        onChange={(event) => setChannelConfigJson(event.target.value)}
        style={{ fontFamily: "monospace", fontSize: "var(--ds-text-sm)" }}
      />
    ) : (
      <AdminChannelConfigFields
        configFields={channel.config_fields}
        channelConfigJson={channelConfigJson}
        setChannelConfigJson={setChannelConfigJson}
        channelFormValues={channelFormValues}
        setChannelFormValues={setChannelFormValues}
        secretFields={channel.secret_fields}
      />
    )}
    </>
  );
}

function ChannelEnableSwitch({ enabled, setEnabled }: { enabled: boolean; setEnabled: Dispatch<SetStateAction<boolean>> }) {
  const locale = useLocale();
  return (
  <label className="admin-form-toggle-row">
    <div className="admin-form-toggle-copy">
      <strong>{text(locale, "Enable channel", "Kanal aktivieren")}</strong>
      <div className="admin-form-help">
        {text(locale, "Activate the channel after saving this configuration.",
          "Den Kanal nach dem Speichern dieser Konfiguration aktivieren.")}
      </div>
    </div>
    <button type="button" aria-label={text(locale, "Enable channel", "Kanal aktivieren")}
      className={`toggle-switch ${enabled ? "toggle-switch--on" : ""}`}
      onClick={() => setEnabled((value) => !value)}
      role="switch"
      aria-checked={enabled}
    />
  </label>
  );
}
