import { text, useLocale, type Locale } from "../../i18n/index";
import { DataTable, type DataTableColumn } from "../../layout/DataTable";
import { EmptyLine } from "../../layout/EmptyLine";
import { StatusLabel } from "../../layout/StatusLabel";
import { statusWords, type AdminOutboundWebhookDeliveryRow } from "./webhookTypes";

type FormatDateTime = (value: string | null | undefined) => string;

type AdminOutboundDeliverySectionProps = {
  totalCount: number;
  visible: boolean;
  setVisible: (value: boolean) => void;
  search: string;
  setSearch: (value: string) => void;
  deliveries: AdminOutboundWebhookDeliveryRow[];
  filteredDeliveries: AdminOutboundWebhookDeliveryRow[];
  formatDateTime: FormatDateTime;
};

function deliveryColumns(formatDateTime: FormatDateTime, locale: Locale): DataTableColumn<AdminOutboundWebhookDeliveryRow>[] {
  return [
    { key: "event", header: text(locale, "Event", "Ereignis"), nowrap: true, render: (delivery) => delivery.event_type },
    {
      key: "webhook",
      header: "Webhook",
      nowrap: true,
      render: (delivery) => delivery.webhook_name || text(locale, "Removed webhook", "Entfernter Webhook"),
    },
    {
      key: "status",
      header: "Status",
      nowrap: true,
      render: (delivery) => (
        <StatusLabel label={statusWords(delivery.status, locale) || text(locale, "Unknown", "Unbekannt")} title={delivery.error || undefined} />
      ),
    },
    { key: "http", header: "HTTP", nowrap: true, align: "end", render: (delivery) => delivery.http_status ?? "—" },
    {
      key: "error",
      header: text(locale, "Error", "Fehler"),
      grow: true,
      render: (delivery) =>
        delivery.error ? (
          <span className="admin-channels__target-cell" title={delivery.error}>{delivery.error}</span>
        ) : (
          ""
        ),
    },
    { key: "request", header: text(locale, "Request", "Anfrage"), nowrap: true, render: (delivery) => delivery.request_id || "—" },
    {
      key: "created",
      header: text(locale, "Created", "Erstellt"),
      nowrap: true,
      render: (delivery) => (delivery.created_at ? formatDateTime(delivery.created_at) : "—"),
    },
  ];
}

// The delivery log as a compact table under its own header (Show/Hide and search stay).
export function AdminOutboundDeliverySection({
  totalCount,
  visible,
  setVisible,
  search,
  setSearch,
  deliveries,
  filteredDeliveries,
  formatDateTime,
}: AdminOutboundDeliverySectionProps) {
  const locale = useLocale();
  return (
    <>
      <div className="admin-panel__section-header" style={{ marginTop: "1.5rem" }}>
        <span>{text(locale, "Outbound deliveries (", "Ausgehende Zustellungen (")}{totalCount})</span>
        <button
          type="button"
          className="admin-panel__action-btn"
          onClick={() => setVisible(!visible)}
        >
          {visible ? text(locale, "Hide", "Ausblenden") : text(locale, "Show", "Anzeigen")}
        </button>
      </div>
      {!visible ? null : deliveries.length === 0 ? (
        <EmptyLine text={text(locale, "No outbound deliveries yet.", "Noch keine ausgehenden Zustellungen.")} testId="outbound-deliveries-empty" />
      ) : (
        <div>
          <div className="admin-panel__toolbar" style={{ marginBottom: "0.75rem" }}>
            <input
              className="admin-panel__search"
              type="search"
              aria-label={text(locale, "Search deliveries", "Zustellungen suchen")}
              value={search}
              onChange={(event) => setSearch(event.target.value)}
              placeholder={text(locale, "Search deliveries…", "Zustellungen suchen…")}
            />
          </div>
          <DataTable<AdminOutboundWebhookDeliveryRow>
            label={text(locale, "Outbound deliveries", "Ausgehende Zustellungen")}
            testId="outbound-deliveries-table"
            rows={filteredDeliveries}
            rowKey={(delivery) => delivery.id}
            empty={{ text: text(locale, "No deliveries match this search.", "Keine Zustellungen passen zu dieser Suche.") }}
            columns={deliveryColumns(formatDateTime, locale)}
          />
        </div>
      )}
    </>
  );
}
