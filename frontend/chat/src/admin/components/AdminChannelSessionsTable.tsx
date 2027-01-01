import { text, useLocale, type Locale } from "../../i18n/index";
import { TimeText } from "../../features/format/TimeText";
import { buildChatSearch } from "../../features/shell/appHelpers";
import { DataTable, type DataTableColumn } from "../../layout/DataTable";
import { StatusLabel } from "../../layout/StatusLabel";
import type { AdminChannelSessionRow } from "./channelTypes";
import "../../features/settingsKit/adminChannels.css";

type AdminChannelSessionsTableProps = {
  sessions: AdminChannelSessionRow[];
  hasChannels: boolean;
  onSetUpChannel: () => void;
};

function sessionLabel(session: AdminChannelSessionRow, locale: Locale) {
  return session.channel_name || session.channel || text(locale, "Channel", "Kanal");
}

const GERMAN_SESSION_STATUSES: Record<string, string> = {
  active: "Aktiv",
  running: "Läuft",
  archived: "Archiviert",
  completed: "Abgeschlossen",
  failed: "Fehlgeschlagen",
};

// A status without a German entry reads as its own words.
function statusWords(status: string, locale: Locale) {
  const words = status.replace(/_/g, " ").trim();
  if (!words) return text(locale, "Unknown", "Unbekannt");
  const english = words.charAt(0).toUpperCase() + words.slice(1);
  return text(locale, english, Object.hasOwn(GERMAN_SESSION_STATUSES, status) ? GERMAN_SESSION_STATUSES[status] : english);
}

function sessionColumns(locale: Locale): DataTableColumn<AdminChannelSessionRow>[] {
  return [
    {
      key: "thread",
      header: text(locale, "Thread", "Unterhaltung"),
      grow: true,
      render: (session) => <span title={session.conversation_id || undefined}>{session.title}</span>,
    },
    {
      key: "channel",
      header: text(locale, "Channel", "Kanal"),
      nowrap: true,
      render: (session) =>
        session.channel_type ? `${sessionLabel(session, locale)} · ${session.channel_type}` : sessionLabel(session, locale),
    },
    { key: "project", header: text(locale, "Workspace", "Arbeitsbereich"), nowrap: true,
      render: (session) => session.project_name || text(locale, "No Workspace", "Kein Arbeitsbereich") },
    {
      key: "status",
      header: text(locale, "State", "Status"),
      nowrap: true,
      render: (session) => <StatusLabel label={statusWords(session.status, locale)} tone="neutral" />,
    },
    { key: "messages", header: text(locale, "Messages", "Nachrichten"), nowrap: true, align: "end", render: (session) => session.message_count },
    {
      key: "activity",
      header: text(locale, "Last activity", "Letzte Aktivität"),
      nowrap: true,
      render: (session) => <TimeText value={session.last_message_at || session.started_at} fallback="" />,
    },
    {
      key: "open",
      header: "",
      nowrap: true,
      render: (session) => (
        <a className="ds-link-button" href={`/chat${buildChatSearch({ sessionId: session.id })}`}>
          {text(locale, "Open", "Öffnen")}
        </a>
      ),
    },
  ];
}

// The channel sessions as one compact table; "Open" goes to the session's conversation.
export function AdminChannelSessionsTable({
  sessions,
  hasChannels,
  onSetUpChannel,
}: AdminChannelSessionsTableProps) {
  const locale = useLocale();
  return (
    <DataTable<AdminChannelSessionRow>
      label={text(locale, "Channel sessions", "Kanalsitzungen")}
      testId="channel-sessions-table"
      rows={sessions}
      rowKey={(session) => session.id}
      empty={
        hasChannels
          ? { text: text(locale, "No channel sessions yet.", "Noch keine Kanalsitzungen.") }
          : {
              text: text(locale, "No channel is set up yet, so no external conversations can start.",
                "Es ist noch kein Kanal eingerichtet, daher können keine externen Unterhaltungen beginnen."),
              action: { label: text(locale, "Set up a channel", "Kanal einrichten"), onClick: onSetUpChannel },
            }
      }
      columns={sessionColumns(locale)}
    />
  );
}
