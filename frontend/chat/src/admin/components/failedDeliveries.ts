import { deliveryStatus, type AdminChannelDeliveryLogRow, type AdminChannelRow } from "./channelTypes";

/** The failed deliveries of one channel. A log without a channel id is not guessed onto one. */
export function failedDeliveries(logs: AdminChannelDeliveryLogRow[], channel: AdminChannelRow): AdminChannelDeliveryLogRow[] {
  return logs.filter((log) => channel.id !== null && log.channel_config_id === channel.id && deliveryStatus(log.status).tone === "problem");
}
