import { text, useLocale } from "../../i18n/index";
import { failedDeliveries } from "./failedDeliveries";
// Failed deliveries, from the channel list to the channel's panel: which channel, to which target and why.
import { TimeText } from "../../features/format/TimeText";
import { StatusLabel } from "../../layout/StatusLabel";
import { channelKey, deliveryStatus, type AdminChannelDeliveryLogRow, type AdminChannelRow } from "./channelTypes";

const SHOWN = 5;

/** Above the channels, only when a delivery failed: each affected channel opens its panel. */
export function ChannelFailuresNote({ channels, logs, onOpen }: {
  channels: AdminChannelRow[]; logs: AdminChannelDeliveryLogRow[]; onOpen: (key: string) => void;
}) {
  const locale = useLocale();
  const affected = channels.map((channel) => ({ channel, count: failedDeliveries(logs, channel).length })).filter((item) => item.count > 0);
  if (!affected.length) return null;
  return (
    <div className="connect-note connect-note--problem connect-note--row" role="note" data-testid="channel-failures">
      <span>{text(locale, "Failed deliveries in:", "Fehlgeschlagene Zustellungen in:")}</span>
      {affected.map(({ channel, count }) => (
        <button key={channelKey(channel)} type="button" className="ds-link-button" onClick={() => onOpen(channelKey(channel))}>
          {`${channel.name} (${count})`}
        </button>
      ))}
    </div>
  );
}

/** In the channel's panel: the failed deliveries with target and reason. */
export function ChannelFailedDeliveries({ failed }: { failed: AdminChannelDeliveryLogRow[] }) {
  const locale = useLocale();
  if (!failed.length) return null;
  const more = failed.length - SHOWN;
  return (
    <section className="connect-note connect-note--problem" aria-label={text(locale, "Failed deliveries", "Fehlgeschlagene Zustellungen")}
      data-testid="channel-failed-deliveries">
      <strong>{text(locale, `Failed deliveries (${failed.length})`, `Fehlgeschlagene Zustellungen (${failed.length})`)}</strong>
      <ul className="connect-list">
        {failed.slice(0, SHOWN).map((log) => {
          const status = deliveryStatus(log.status, locale);
          const target = log.target || text(locale, "no target", "kein Ziel");
          return (
            <li key={log.id}>
              <StatusLabel label={status.label} tone={status.tone} />
              <span>
                {`${text(locale, "To", "An")} ${target}`}
                {log.created_at ? <>{" · "}<TimeText value={log.created_at} fallback="" /></> : null}
              </span>
              <span className="connect-reason">{log.last_error || text(locale, "No reason was recorded.", "Es wurde kein Grund erfasst.")}</span>
            </li>
          );
        })}
      </ul>
      {more > 0 ? <p>{text(locale, `${more} more under Outbound messages.`, `${more} weitere unter „Ausgehende Nachrichten“.`)}</p> : null}
    </section>
  );
}
