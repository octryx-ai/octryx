import { text, useLocale, type Locale } from "../../i18n/index";
import { TimeText } from "../../features/format/TimeText";
import { DataTable, type DataTableColumn } from "../../layout/DataTable";
import { StatusLabel } from "../../layout/StatusLabel";
import {
  deliveryStatus,
  type AdminChannelDeliveryLogRow,
  type AdminChannelRow,
  type ProjectOptionRow,
} from "./channelTypes";
import "../../features/settingsKit/adminChannels.css";

type AdminChannelDeliveryLogPanelProps = {
  logs: AdminChannelDeliveryLogRow[];
  channels: AdminChannelRow[];
  projects: ProjectOptionRow[];
  onSetUpChannel: () => void;
};

function channelName(channels: AdminChannelRow[], channelId: number | null, locale: Locale) {
  if (channelId == null) {
    return text(locale, "Any active channel", "Beliebiger aktiver Kanal");
  }
  return (
    channels.find((channel) => channel.id === channelId)?.name ||
    `${text(locale, "Channel", "Kanal")} ${channelId}`
  );
}

function projectName(
  projects: ProjectOptionRow[],
  log: AdminChannelDeliveryLogRow,
  locale: Locale,
) {
  return (
    log.project_name ||
    projects.find((project) => project.id === log.project_id)?.name ||
    text(locale, "No project", "Kein Workspace")
  );
}

function shortTarget(target: string) {
  if (target.length <= 72) {
    return target;
  }
  return `${target.slice(0, 34)}...${target.slice(-28)}`;
}

function deliveryLogColumns({
  channels,
  projects,
}: Pick<AdminChannelDeliveryLogPanelProps, "channels" | "projects">,
locale: Locale): DataTableColumn<AdminChannelDeliveryLogRow>[] {
  return [
    {
      key: "status",
      header: "Status",
      nowrap: true,
      render: (log) => {
        const status = deliveryStatus(log.status, locale);
        return <StatusLabel label={status.label} tone={status.tone} title={log.last_error || undefined} />;
      },
    },
    {
      key: "channel",
      header: text(locale, "Channel", "Kanal"),
      nowrap: true,
      render: (log) => `${channelName(channels, log.channel_config_id, locale)} · ${log.channel_type}`,
    },
    { key: "project", header: "Workspace", nowrap: true, render: (log) => projectName(projects, log, locale) },
    { key: "event", header: text(locale, "Event", "Ereignis"), nowrap: true, render: (log) => log.event_type },
    {
      key: "target",
      header: text(locale, "Target", "Ziel"),
      grow: true,
      render: (log) => <span className="admin-channels__target-cell" title={log.target}>{shortTarget(log.target)}</span>,
    },
    { key: "retries", header: text(locale, "Retries", "Wiederholungen"), nowrap: true, align: "end", render: (log) => log.retry_count },
    {
      key: "sent",
      header: text(locale, "Sent", "Gesendet"),
      nowrap: true,
      render: (log) => <TimeText value={log.sent_at || log.created_at} fallback="" />,
    },
    {
      key: "error",
      header: text(locale, "Error", "Fehler"),
      render: (log) => (log.last_error ? <span className="admin-channels__target-cell" title={log.last_error}>{log.last_error}</span> : ""),
    },
  ];
}

export function AdminChannelDeliveryLogPanel({
  logs,
  channels,
  projects,
  onSetUpChannel,
}: AdminChannelDeliveryLogPanelProps) {
  const locale = useLocale();
  // No count cards and no section header; the messages as one compact table.
  return (
    <DataTable<AdminChannelDeliveryLogRow>
      label={text(locale, "Outbound messages", "Ausgehende Nachrichten")}
      testId="channel-delivery-log"
      rows={logs}
      rowKey={(log) => log.id}
      empty={
        channels.length > 0
          ? { text: text(locale, "No outbound channel messages yet.", "Noch keine ausgehenden Kanalnachrichten.") }
          : {
              text: text(locale, "No channel is set up yet, so nothing can be sent.",
                "Es ist noch kein Kanal eingerichtet, daher kann nichts gesendet werden."),
              action: { label: text(locale, "Set up a channel", "Kanal einrichten"), onClick: onSetUpChannel },
            }
      }
      columns={deliveryLogColumns({ channels, projects }, locale)}
    />
  );
}
