import { formatRelativeTime } from "../../../features/format/formatters";
import { text, useLocale, type Locale } from "../../../i18n/index";
import { AutomationIcon } from "../automation/AutomationIcon";
import { DataTable, type DataTableColumn } from "../../../layout/DataTable";
import { StatusLabel } from "../../../layout/StatusLabel";
import "../../../features/navigation/adminDetailFacts.css";
import {
  outcomeLabel,
  outcomeStatusTone,
  type InboundEvent,
} from "./inboundWebhookModel";

const receivedColumn = (locale: Locale): DataTableColumn<InboundEvent> => ({
  key: "time",
  header: text(locale, "Received", "Empfangen"),
  nowrap: true,
  render: (event) => formatRelativeTime(event.received_at),
});

const webhookColumn = (locale: Locale): DataTableColumn<InboundEvent> => ({
  key: "webhook",
  header: "Webhook",
  nowrap: true,
  render: (event) => (
    <span className="admin-detail-name">
      <AutomationIcon kind={event.source_type || "generic"} small />
      <span>{event.webhook_name || text(locale, "Removed webhook", "Entfernter Webhook")}</span>
    </span>
  ),
});

const alertColumns = (locale: Locale): DataTableColumn<InboundEvent>[] => [
  {
    key: "alert",
    header: text(locale, "Alert", "Alarm"),
    nowrap: true,
    render: (event) => `${event.title || outcomeLabel(event.outcome, locale)}${event.is_test ? " (test)" : ""}`,
  },
  {
    key: "message",
    header: "Details",
    grow: true,
    render: (event) => <span title={event.error || undefined}>{event.message}</span>,
  },
  {
    key: "outcome",
    header: text(locale, "Outcome", "Ergebnis"),
    nowrap: true,
    render: (event) => (
      <StatusLabel label={outcomeLabel(event.outcome, locale)} tone={outcomeStatusTone(event.outcome)} />
    ),
  },
  {
    key: "run",
    header: text(locale, "Run", "Ausführung"),
    nowrap: true,
    render: (event) =>
      event.session_id ? (
        <a className="ds-link-button" href={`/chat?session_id=${encodeURIComponent(event.session_id)}`}>
          {text(locale, "Open run", "Ausführung öffnen")}
        </a>
      ) : (
        ""
      ),
  },
];

// Recent alerts as a compact table with their outcome in words, never as its code
// ("rejected_replay" reads "Duplicate"); "Open run" goes to the run's conversation.
export function InboundEventRows({
  events,
  showWebhook = false,
}: {
  events: InboundEvent[];
  showWebhook?: boolean;
}) {
  const locale = useLocale();
  const columns = [receivedColumn(locale), ...(showWebhook ? [webhookColumn(locale)] : []), ...alertColumns(locale)];
  return (
    <DataTable<InboundEvent>
      label={text(locale, "Alerts", "Alarme")}
      testId="inbound-events"
      rows={events}
      rowKey={(event) => event.id}
      empty={{ text: text(locale, "No alerts yet.", "Noch keine Alarme.") }}
      columns={columns}
    />
  );
}
