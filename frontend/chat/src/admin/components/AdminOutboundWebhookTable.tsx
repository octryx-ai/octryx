import { text, useLocale, type Locale } from "../../i18n/index";
import { DataTable, type DataTableColumn } from "../../layout/DataTable";
import { StatusLabel } from "../../layout/StatusLabel";
import { lastDeliveryFailed, statusWords, type AdminOutboundWebhookRow, type ProjectOptionRow } from "./webhookTypes";
import { ActionMenu } from "../../features/workflowSurfaces/ActionMenu";

type AdminOutboundWebhookTableProps = {
  outboundWebhooks: AdminOutboundWebhookRow[];
  projects: ProjectOptionRow[];
  onEdit: (webhook: AdminOutboundWebhookRow) => void;
  onToggleActive: (webhook: AdminOutboundWebhookRow) => Promise<void>;
  // Asks for the in-app confirmation (AdminOutboundWebhooksSection); the row only offers it in its ⋯ menu.
  onDelete: (webhook: AdminOutboundWebhookRow) => void;
  // The webhook whose side panel (edit drawer) is open.
  selectedKey?: string | null;
};

function webhookColumns(projects: ProjectOptionRow[], locale: Locale): DataTableColumn<AdminOutboundWebhookRow>[] {
  return [
    { key: "name", header: "Name", nowrap: true, render: (hook) => hook.name },
    {
      key: "url",
      header: text(locale, "Target", "Ziel"),
      grow: true,
      render: (hook) => <span className="admin-channels__target-cell" title={hook.url_masked}>{hook.url_masked}</span>,
    },
    {
      key: "scope",
      header: "Workspace",
      nowrap: true,
      render: (hook) => projects.find((project) => project.id === hook.project_id)?.name || "Global",
    },
    {
      key: "events",
      header: text(locale, "Events", "Ereignisse"),
      render: (hook) => {
        const events = hook.event_types.join(", ");
        return <span className="admin-channels__target-cell" title={events}>{events}</span>;
      },
    },
    {
      key: "state",
      header: text(locale, "State", "Zustand"),
      nowrap: true,
      render: (hook) => <StatusLabel label={hook.is_active ? text(locale, "Active", "Aktiv") : text(locale, "Inactive", "Inaktiv")} tone="neutral" />,
    },
    {
      key: "last",
      header: text(locale, "Last delivery", "Letzte Zustellung"),
      nowrap: true,
      render: (hook) =>
        hook.last_delivery_status ? (
          <StatusLabel label={statusWords(hook.last_delivery_status, locale)} tone={lastDeliveryFailed(hook) ? "problem" : undefined} title={hook.last_error || undefined} />
        ) : (
          text(locale, "None yet", "Noch keine")
        ),
    },
  ];
}

// The outbound webhooks as one compact table; a row opens its side panel (edit), the ⋯ menu holds
// Enable/Disable and Delete.
export function AdminOutboundWebhookTable({
  outboundWebhooks,
  projects,
  onEdit,
  onToggleActive,
  onDelete,
  selectedKey = null,
}: AdminOutboundWebhookTableProps) {
  const locale = useLocale();
  // The ones whose last delivery failed come first.
  const rows = [...outboundWebhooks].sort((left, right) => Number(lastDeliveryFailed(right)) - Number(lastDeliveryFailed(left)));
  return (
    <DataTable<AdminOutboundWebhookRow>
      label={text(locale, "Outbound webhooks", "Ausgehende Webhooks")}
      testId="outbound-webhooks-table"
      rows={rows}
      rowKey={(hook) => hook.id}
      onOpen={onEdit}
      selectedKey={selectedKey}
      empty={{ text: text(locale, "No outbound webhooks configured yet.", "Noch keine ausgehenden Webhooks eingerichtet.") }}
      columns={webhookColumns(projects, locale)}
      rowMenu={(hook) => (
        <ActionMenu
          row={{ objectName: hook.name }}
          items={[
            { label: text(locale, "Edit", "Bearbeiten"), onSelect: () => onEdit(hook) },
            { label: hook.is_active ? text(locale, "Disable", "Deaktivieren") : text(locale, "Enable", "Aktivieren"), onSelect: () => void onToggleActive(hook) },
            { label: text(locale, "Delete…", "Löschen…"), danger: true, onSelect: () => onDelete(hook) },
          ]}
        />
      )}
    />
  );
}
