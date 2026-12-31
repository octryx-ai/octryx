import { useState } from "react";

import { text, useLocale, type Locale } from "../../i18n/index";
import { SidePanel } from "../../layout/SidePanel";
import { AdminChannelTargetField } from "../../features/navigation/AdminChannelTargetField";
import type {
  AdminChannelDeliveryTargetRow,
  AdminChannelRow,
  ProjectOptionRow,
} from "./channelTypes";
import { EmptyLine } from "../../layout/EmptyLine";
import { DataTable } from "../../layout/DataTable";
import { StatusLabel } from "../../layout/StatusLabel";
import { ActionMenu } from "../../features/workflowSurfaces/ActionMenu";
import { PROBLEM_EVENT, PROBLEM_EVENT_LABEL } from "../../features/notifications/problemAlertsModel";
import "../../features/settingsKit/adminChannels.css";

// Only events that this pipeline actually delivers to a Workspace target (the backend's
// SUPPORTED_DELIVERY_EVENTS); the worker, scheduler and action events never reached it.
const DELIVERY_EVENT_OPTIONS = [
  { value: "approval.requested", label: "An approval is waiting" },
  { value: "trace.alert.triggered", label: "A trace alert fired" },
];

const GERMAN_EVENT_LABELS: Record<string, string> = {
  "approval.requested": "Eine Freigabe steht aus",
  "trace.alert.triggered": "Ein Trace-Alarm wurde ausgelöst",
  [PROBLEM_EVENT]: "Probleme mit Läufen und Geräten",
};

type AdminChannelDeliveryTargetsPanelProps = {
  channels: AdminChannelRow[];
  projects: ProjectOptionRow[];
  targets: AdminChannelDeliveryTargetRow[];
  projectId: string;
  setProjectId: (value: string) => void;
  eventType: string;
  setEventType: (value: string) => void;
  channelId: string;
  setChannelId: (value: string) => void;
  target: string;
  setTarget: (value: string) => void;
  loading: boolean;
  error: string | null;
  // Resolves true once the target is saved; the side panel then closes.
  onCreate: () => Promise<boolean>;
  onDelete: (target: AdminChannelDeliveryTargetRow) => void;
  onSetUpChannel: () => void;
};

function projectName(projects: ProjectOptionRow[], projectId: string | null, locale: Locale) {
  return projects.find((project) => project.id === projectId)?.name || text(locale, "No project", "Kein Workspace");
}

function channelName(channels: AdminChannelRow[], channelId: number | null, locale: Locale) {
  if (channelId == null) return text(locale, "Any active Teams channel", "Beliebiger aktiver Teams-Kanal");
  return channels.find((channel) => channel.id === channelId)?.name || `${text(locale, "Channel", "Kanal")} ${channelId}`;
}

// Teams alerts for run and device problems (Problem alerts) are Teams subscriptions too, so they are listed here.
const LISTED_EVENT_LABELS = [...DELIVERY_EVENT_OPTIONS, { value: PROBLEM_EVENT, label: PROBLEM_EVENT_LABEL }];

function eventLabel(value: string, locale: Locale) {
  const english = LISTED_EVENT_LABELS.find((option) => option.value === value)?.label || value;
  return text(locale, english, GERMAN_EVENT_LABELS[value] ?? english);
}

/** One row per target; Remove sits in the row's menu. */
function DeliveryTargetsTable({ targets, projects, channels, onDelete }: Pick<
  AdminChannelDeliveryTargetsPanelProps, "targets" | "projects" | "channels" | "onDelete"
>) {
  const locale = useLocale();
  return (
    <DataTable<AdminChannelDeliveryTargetRow>
      label={text(locale, "Teams delivery targets", "Teams-Zustellziele")}
      testId="delivery-targets-table"
      rows={targets}
      rowKey={(row) => row.id}
      columns={[
        { key: "project", header: "Workspace", nowrap: true, render: (row) => projectName(projects, row.project_id, locale) },
        { key: "event", header: text(locale, "Event", "Ereignis"), nowrap: true, render: (row) => eventLabel(row.event_type, locale) },
        { key: "channel", header: text(locale, "Channel", "Kanal"), nowrap: true,
          render: (row) => channelName(channels, row.channel_config_id, locale) },
        {
          key: "target",
          header: text(locale, "Target", "Ziel"),
          grow: true,
          render: (row) => <span className="admin-channels__target-cell" title={row.target}>{row.target}</span>,
        },
        {
          key: "status",
          header: text(locale, "State", "Status"),
          nowrap: true,
          render: (row) => <StatusLabel label={row.is_active ? text(locale, "Active", "Aktiv") : text(locale, "Inactive", "Inaktiv")} />,
        },
      ]}
      rowMenu={(row) => (
        <ActionMenu
          row={{ objectName: eventLabel(row.event_type, locale) }}
          items={[{ label: text(locale, "Remove", "Entfernen"), danger: true, onSelect: () => onDelete(row) }]}
        />
      )}
    />
  );
}

export function AdminChannelDeliveryTargetsPanel(props: AdminChannelDeliveryTargetsPanelProps) {
  const { channels, projects, targets, onDelete, onSetUpChannel } = props;
  const locale = useLocale();
  const [adding, setAdding] = useState(false);
  const teamsChannels = channels.filter(
    (channel) => channel.plugin_id === "msteams" && channel.id != null,
  );

  return (
    <div className="admin-channels__targets">
      <div className="admin-panel__section-header">
        <span>{text(locale, "Teams delivery targets (", "Teams-Zustellziele (")}{targets.length})</span>
        {teamsChannels.length > 0 ? (
          <button
            type="button"
            className="admin-panel__action-btn"
            onClick={() => setAdding(true)}
            data-testid="delivery-target-add"
          >
            {text(locale, "Add delivery target", "Zustellziel hinzufügen")}
          </button>
        ) : null}
      </div>

      {/* A compact table; Remove sits in the row's ⋯ menu. */}
      {targets.length > 0 ? (
        <DeliveryTargetsTable targets={targets} projects={projects} channels={channels} onDelete={onDelete} />
      ) : null}

      {teamsChannels.length === 0 ? (
        <EmptyLine
          text={text(locale, "Delivery targets need a Microsoft Teams channel.", "Zustellziele benötigen einen Microsoft-Teams-Kanal.")}
          action={{ label: text(locale, "Set up a channel", "Kanal einrichten"), onClick: onSetUpChannel }}
          testId="delivery-targets-need-teams"
        />
      ) : targets.length === 0 ? (
        <EmptyLine
          text={text(locale, "No delivery targets yet.", "Noch keine Zustellziele.")}
          action={{ label: text(locale, "Add delivery target", "Zustellziel hinzufügen"), onClick: () => setAdding(true) }}
          testId="delivery-targets-empty"
        />
      ) : null}
      {adding && teamsChannels.length > 0 ? (
        <DeliveryTargetForm {...props} teamsChannels={teamsChannels} onClose={() => setAdding(false)} />
      ) : null}
    </div>
  );
}

// "Add delivery target" in the one side panel over the list: labelled fields, Cancel and the
// primary action at the bottom right.
function DeliveryTargetForm({
  projects,
  projectId,
  setProjectId,
  eventType,
  setEventType,
  channelId,
  setChannelId,
  target,
  setTarget,
  loading,
  error,
  onCreate,
  teamsChannels,
  onClose,
}: AdminChannelDeliveryTargetsPanelProps & { teamsChannels: AdminChannelRow[]; onClose: () => void }) {
  const locale = useLocale();
  const create = async () => {
    if (await onCreate()) onClose();
  };
  return (
    <SidePanel
      title={text(locale, "Add delivery target", "Zustellziel hinzufügen")}
      subtitle="Microsoft Teams"
      onClose={onClose}
      testId="delivery-target-panel"
      footer={(
        <>
          <button type="button" className="admin-panel__action-btn" onClick={onClose}>
            {text(locale, "Cancel", "Abbrechen")}
          </button>
          <button
            type="button"
            className="admin-panel__action-btn admin-panel__action-btn--primary"
            onClick={() => void create()}
            disabled={loading}
          >
            {loading ? text(locale, "Saving…", "Wird gespeichert…") : text(locale, "Add delivery target", "Zustellziel hinzufügen")}
          </button>
        </>
      )}
    >
      <DeliveryTargetFields projects={projects} projectId={projectId} setProjectId={setProjectId} eventType={eventType}
        setEventType={setEventType} channelId={channelId} setChannelId={setChannelId} target={target} setTarget={setTarget}
        teamsChannels={teamsChannels} />
      {error ? <div className="admin-panel__form-error">{error}</div> : null}
    </SidePanel>
  );
}

type DeliveryTargetFieldsProps = Pick<
  AdminChannelDeliveryTargetsPanelProps,
  "projects" | "projectId" | "setProjectId" | "eventType" | "setEventType" | "channelId" | "setChannelId" | "target" | "setTarget"
> & { teamsChannels: AdminChannelRow[] };

/** Workspace, event, Teams channel configuration and the target. */
function DeliveryTargetFields({
  projects, projectId, setProjectId, eventType, setEventType, channelId, setChannelId, target, setTarget, teamsChannels,
}: DeliveryTargetFieldsProps) {
  const locale = useLocale();
  return (
    <div className="admin-form-grid">
      <div className="admin-form-field admin-form-grid__full">
        <label className="admin-form-field__label" htmlFor="delivery-target-project">
          Workspace
        </label>
        <select id="delivery-target-project" value={projectId} onChange={(event) => setProjectId(event.target.value)}>
          <option value="">{text(locale, "Select a Workspace", "Workspace auswählen")}</option>
          {projects.map((project) => (
            <option key={project.id} value={project.id}>
              {project.name}
            </option>
          ))}
        </select>
      </div>
      <div className="admin-form-field admin-form-grid__full">
        <label className="admin-form-field__label" htmlFor="delivery-target-event">
          {text(locale, "Event", "Ereignis")}
        </label>
        <select id="delivery-target-event" value={eventType} onChange={(event) => setEventType(event.target.value)}>
          {DELIVERY_EVENT_OPTIONS.map((option) => (
            <option key={option.value} value={option.value}>
              {eventLabel(option.value, locale)}
            </option>
          ))}
        </select>
      </div>
      <div className="admin-form-field admin-form-grid__full">
        <label className="admin-form-field__label" htmlFor="delivery-target-channel">
          {text(locale, "Teams channel configuration", "Teams-Kanalkonfiguration")}
        </label>
        <select id="delivery-target-channel" value={channelId} onChange={(event) => setChannelId(event.target.value)}>
          <option value="">{channelName(teamsChannels, null, locale)}</option>
          {teamsChannels.map((channel) => (
            <option key={channel.id ?? channel.name} value={channel.id ?? ""}>
              {channel.name}
            </option>
          ))}
        </select>
        <span className="admin-form-help">
          {text(locale, "The bot connection used to post the message.", "Die Bot-Verbindung, über die die Nachricht gesendet wird.")}
        </span>
      </div>
      <AdminChannelTargetField target={target} setTarget={setTarget} />
    </div>
  );
}
