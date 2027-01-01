// Channels tab: the side panel of one channel (facts, Reload, Enable/Disable, Configure, Remove in the menu).
import { text, useLocale } from "../../i18n/index";
import { TimeText } from "../../features/format/TimeText";
import { AdminDetailFacts } from "../../features/navigation/AdminDetailFacts";
import { SidePanel } from "../../layout/SidePanel";
import { StatusLabel } from "../../layout/StatusLabel";
import { ActionMenu } from "../../features/workflowSurfaces/ActionMenu";
import { ChannelFailedDeliveries } from "./AdminChannelFailures";
import { channelState, type AdminChannelDeliveryLogRow, type AdminChannelRow } from "./channelTypes";

type AdminChannelSidePanelProps = {
  openChannel: AdminChannelRow;
  failed: AdminChannelDeliveryLogRow[];
  closeChannelPanel: () => void;
  removeChannel: (channel: AdminChannelRow) => Promise<void>;
  reloadChannel: (channel: AdminChannelRow) => Promise<void>;
  updateChannelEnabled: (channel: AdminChannelRow, enabled: boolean) => Promise<void>;
  openChannelConfig: (channel: AdminChannelRow) => void;
};

// The panel's footer: Reload, Enable/Disable and, last, Configure (it closes the panel and opens the form).
function ChannelPanelActions({
  openChannel, closeChannelPanel, reloadChannel, updateChannelEnabled, openChannelConfig,
}: Pick<
  AdminChannelSidePanelProps,
  "openChannel" | "closeChannelPanel" | "reloadChannel" | "updateChannelEnabled" | "openChannelConfig"
>) {
  const locale = useLocale();
  return (
    <>
      <button
        type="button"
        className="admin-panel__action-btn"
        onClick={() => void reloadChannel(openChannel)}
      >
        {text(locale, "Reload", "Neu laden")}
      </button>
      <button
        type="button"
        className="admin-panel__action-btn"
        onClick={() =>
          void updateChannelEnabled(openChannel, !openChannel.enabled)
        }
      >
        {openChannel.enabled ? text(locale, "Disable", "Deaktivieren") : text(locale, "Enable", "Aktivieren")}
      </button>
      <button
        type="button"
        className="admin-panel__action-btn admin-panel__action-btn--primary"
        onClick={() => {
          closeChannelPanel();
          openChannelConfig(openChannel);
        }}
      >
        {text(locale, "Configure", "Konfigurieren")}
      </button>
    </>
  );
}

function ChannelFacts({ openChannel }: Pick<AdminChannelSidePanelProps, "openChannel">) {
  const locale = useLocale();
  return (
    <AdminDetailFacts
      testId="channel-facts"
      facts={[
        {
          label: text(locale, "State", "Status"),
          value: <StatusLabel label={channelState(openChannel, locale)} tone="neutral" />,
        },
        { label: text(locale, "Type", "Typ"), value: openChannel.plugin_id },
        { label: text(locale, "Workspace", "Arbeitsbereich"), value: openChannel.project_name || text(locale, "No Workspace", "Kein Arbeitsbereich") },
        { label: text(locale, "Description", "Beschreibung"), value: openChannel.description },
        { label: "Webhook", value: openChannel.webhook_url },
        {
          label: text(locale, "Updated", "Aktualisiert"),
          value: openChannel.updated_at
            ? <TimeText value={openChannel.updated_at} fallback="" />
            : text(locale, "Not updated yet", "Noch nicht aktualisiert"),
        },
      ]}
    />
  );
}

export function AdminChannelSidePanel({
  openChannel, failed, closeChannelPanel, removeChannel, reloadChannel, updateChannelEnabled, openChannelConfig,
}: AdminChannelSidePanelProps) {
  const locale = useLocale();
  return (
    <SidePanel
      title={openChannel.name}
      subtitle={`${text(locale, "Channel", "Kanal")} · ${openChannel.plugin_id}`}
      onClose={closeChannelPanel}
      testId="channel-panel"
      // Remove sits in the ⋯ menu at the top: a menu in the footer would open below the screen.
      headerActions={(
        <ActionMenu
          row={{ objectName: openChannel.name }}
          items={[
            {
              label: text(locale, "Remove…", "Entfernen…"),
              danger: true,
              onSelect: () => void removeChannel(openChannel),
            },
          ]}
        />
      )}
      footer={(
        <ChannelPanelActions openChannel={openChannel} closeChannelPanel={closeChannelPanel} reloadChannel={reloadChannel}
          updateChannelEnabled={updateChannelEnabled} openChannelConfig={openChannelConfig} />
      )}
    >
      <ChannelFailedDeliveries failed={failed} />
      {openChannel.project_name ? null : (
        <p className="connect-note" role="note" data-testid="channel-no-workspace">
          {text(locale, "No Workspace is set for this channel. Choose one under Configure.",
            "Für diesen Kanal ist kein Arbeitsbereich festgelegt. Wählen Sie einen unter „Konfigurieren“.")}
        </p>
      )}
      <ChannelFacts openChannel={openChannel} />
    </SidePanel>
  );
}
