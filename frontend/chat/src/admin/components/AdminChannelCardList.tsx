import type { ReactNode } from "react";
import { text, useLocale, type Locale } from "../../i18n/index";
import { DataTable, type DataTableColumn } from "../../layout/DataTable";
import { StatusLabel } from "../../layout/StatusLabel";
import { TimeText } from "../../features/format/TimeText";
import { ActionMenu } from "../../features/workflowSurfaces/ActionMenu";
import { channelKey, channelState, type AdminChannelRow } from "./channelTypes";
import "../../features/navigation/adminDetailFacts.css";

type AdminChannelCardListProps = {
  channels: AdminChannelRow[];
  getChannelIconColor: (pluginId: string) => string;
  renderChannelIcon: (pluginId: string) => ReactNode;
  onToggleEnabled: (
    channel: AdminChannelRow,
    enabled: boolean,
  ) => Promise<void>;
  onConfigure: (channel: AdminChannelRow) => void;
  onReload: (channel: AdminChannelRow) => Promise<void>;
  onRemove: (channel: AdminChannelRow) => Promise<void>;
  onAdd?: () => void;
  // A row opens the channel's side panel.
  onOpen?: (channel: AdminChannelRow) => void;
  selectedKey?: string | null;
};

type ChannelPresentation = Pick<
  AdminChannelCardListProps,
  "getChannelIconColor" | "renderChannelIcon"
>;

function channelColumns({
  getChannelIconColor,
  renderChannelIcon,
}: ChannelPresentation, locale: Locale): DataTableColumn<AdminChannelRow>[] {
  return [
    {
      key: "name",
      header: "Name",
      grow: true,
      render: (channel) => (
        <span className="admin-detail-name">
          <span
            className="admin-detail-name__icon"
            style={{ color: getChannelIconColor(channel.plugin_id) }}
            aria-hidden="true"
          >
            {renderChannelIcon(channel.plugin_id)}
          </span>
          <span>{channel.name}</span>
        </span>
      ),
    },
    { key: "type", header: text(locale, "Type", "Typ"), nowrap: true, render: (channel) => channel.plugin_id },
    { key: "workspace", header: text(locale, "Workspace", "Arbeitsbereich"), nowrap: true,
      render: (channel) => channel.project_name || text(locale, "No Workspace", "Kein Arbeitsbereich") },
    {
      key: "state",
      header: text(locale, "State", "Status"),
      nowrap: true,
      // A running channel is the normal state: neutral, not "in progress".
      render: (channel) => <StatusLabel label={channelState(channel, locale)} tone="neutral" />,
    },
    {
      key: "updated",
      header: text(locale, "Updated", "Aktualisiert"),
      nowrap: true,
      render: (channel) => (channel.updated_at ? <TimeText value={channel.updated_at} fallback="" /> : text(locale, "Never", "Nie")),
    },
  ];
}

// The configured channels as one compact table; details and the actions open in
// the side panel (AdminChannelsTab), the row ⋯ menu repeats them with Remove last.
export function AdminChannelCardList({
  channels,
  getChannelIconColor,
  renderChannelIcon,
  onToggleEnabled,
  onConfigure,
  onReload,
  onRemove,
  onAdd,
  onOpen,
  selectedKey = null,
}: AdminChannelCardListProps) {
  const locale = useLocale();
  return (
    <DataTable<AdminChannelRow>
      label={text(locale, "Channels", "Kanäle")}
      testId="channels-table"
      rows={channels}
      rowKey={channelKey}
      onOpen={onOpen}
      selectedKey={selectedKey}
      empty={{
        text: text(locale, "No channels yet.", "Noch keine Kanäle."),
        action: onAdd ? { label: text(locale, "Add channel", "Kanal hinzufügen"), onClick: onAdd } : undefined,
        testId: "channels-empty",
      }}
      columns={channelColumns({ getChannelIconColor, renderChannelIcon }, locale)}
      rowMenu={(channel) => (
        <ActionMenu
          row={{ objectName: channel.name }}
          items={[
            { label: text(locale, "Configure", "Konfigurieren"), onSelect: () => onConfigure(channel) },
            {
              label: channel.enabled ? text(locale, "Disable", "Deaktivieren") : text(locale, "Enable", "Aktivieren"),
              onSelect: () => void onToggleEnabled(channel, !channel.enabled),
            },
            { label: text(locale, "Reload", "Neu laden"), onSelect: () => void onReload(channel) },
            { label: text(locale, "Remove…", "Entfernen…"), danger: true, onSelect: () => void onRemove(channel) },
          ]}
        />
      )}
    />
  );
}
