import type { Dispatch, ReactNode, SetStateAction } from "react";
import { text, type Locale } from "../../i18n/index";

export type ProjectOptionRow = {
  id: string;
  name: string;
};

export type AdminChannelConfigFieldRow = {
  name: string;
  type: string;
  required?: boolean;
  default?: unknown;
  description?: string;
  options?: string[];
  secret?: boolean;
};

export type AdminChannelRow = {
  id: number | null;
  plugin_id: string;
  name: string;
  description: string;
  project_id: string | null;
  project_name: string | null;
  enabled: boolean;
  config: Record<string, unknown>;
  status: string;
  updated_at: string | null;
  config_fields: AdminChannelConfigFieldRow[];
  webhook_url?: string | null;
  // Secrets are write-only: the server reports only whether one is stored.
  secret_fields?: Record<string, { has_value: boolean }>;
};

export type AdminChannelSessionRow = {
  id: string;
  status: string;
  project_id: string | null;
  project_name: string | null;
  agent_type: string;
  title: string;
  channel: string | null;
  channel_id: string | null;
  channel_name: string | null;
  channel_key: string | null;
  conversation_id: string | null;
  channel_type: string | null;
  sender_id: string | null;
  message_count: number;
  started_at: string | null;
  ended_at: string | null;
  last_message_at: string | null;
};

export type AdminChannelDeliveryTargetRow = {
  id: string;
  user_id: string | null;
  project_id: string | null;
  event_type: string;
  channel_type: string;
  channel_config_id: number | null;
  target: string;
  template_id: string | null;
  is_active: boolean;
  created_by: string;
  created_at: string | null;
  updated_at: string | null;
};

export type AdminChannelDeliveryLogRow = {
  id: string;
  notification_id: string | null;
  subscription_id: string | null;
  template_id: string | null;
  user_id: string | null;
  project_id: string | null;
  project_name?: string | null;
  event_type: string;
  channel_type: string;
  channel_config_id: number | null;
  target: string;
  subject: string | null;
  body: string | null;
  status: string;
  retry_count: number;
  next_retry_at: string | null;
  last_error: string | null;
  sent_at: string | null;
  created_at: string | null;
  updated_at: string | null;
};

export type ReadJsonFn = <T>(input: string, init?: RequestInit) => Promise<T>;

export type AdminChannelsTabProps = {
  channels: AdminChannelRow[];
  channelSessions: AdminChannelSessionRow[];
  channelDeliveryTargets: AdminChannelDeliveryTargetRow[];
  channelDeliveryLogs: AdminChannelDeliveryLogRow[];
  setChannelDeliveryTargets: Dispatch<
    SetStateAction<AdminChannelDeliveryTargetRow[]>
  >;
  channelDeliveryProjectId: string;
  setChannelDeliveryProjectId: Dispatch<SetStateAction<string>>;
  channelDeliveryEventType: string;
  setChannelDeliveryEventType: Dispatch<SetStateAction<string>>;
  channelDeliveryChannelId: string;
  setChannelDeliveryChannelId: Dispatch<SetStateAction<string>>;
  channelDeliveryTarget: string;
  setChannelDeliveryTarget: Dispatch<SetStateAction<string>>;
  channelDeliveryLoading: boolean;
  setChannelDeliveryLoading: Dispatch<SetStateAction<boolean>>;
  channelDeliveryError: string | null;
  setChannelDeliveryError: Dispatch<SetStateAction<string | null>>;
  projects: ProjectOptionRow[];
  availableLoading: boolean;
  setAvailableLoading: Dispatch<SetStateAction<boolean>>;
  showAddChannel: boolean;
  setShowAddChannel: Dispatch<SetStateAction<boolean>>;
  availableChannels: AdminChannelRow[];
  setAvailableChannels: Dispatch<SetStateAction<AdminChannelRow[]>>;
  channelCatalogSearch: string;
  setChannelCatalogSearch: Dispatch<SetStateAction<string>>;
  filteredAvailableChannels: AdminChannelRow[];
  configuringChannel: AdminChannelRow | null;
  setConfiguringChannel: Dispatch<SetStateAction<AdminChannelRow | null>>;
  channelFormName: string;
  setChannelFormName: Dispatch<SetStateAction<string>>;
  channelFormProjectId: string;
  setChannelFormProjectId: Dispatch<SetStateAction<string>>;
  channelFormEnabled: boolean;
  setChannelFormEnabled: Dispatch<SetStateAction<boolean>>;
  channelConfigJson: string;
  setChannelConfigJson: Dispatch<SetStateAction<string>>;
  channelFormValues: Record<string, unknown>;
  setChannelFormValues: Dispatch<SetStateAction<Record<string, unknown>>>;
  channelShowRawJson: boolean;
  setChannelShowRawJson: Dispatch<SetStateAction<boolean>>;
  channelFormLoading: boolean;
  setChannelFormLoading: Dispatch<SetStateAction<boolean>>;
  channelFormError: string | null;
  setChannelFormError: Dispatch<SetStateAction<string | null>>;
  getChannelIconColor: (pluginId: string) => string;
  renderChannelIcon: (pluginId: string) => ReactNode;
  readJson: ReadJsonFn;
  reloadChannelsTab: () => void;
};

export function channelKey(channel: AdminChannelRow): string {
  return channel.id != null ? String(channel.id) : `${channel.plugin_id}-${channel.name}`;
}

/** Enabled, Running or Off, from the configured switch and the worker state. */
export function channelState(channel: AdminChannelRow, locale: Locale = "en"): string {
  if (!channel.enabled) return text(locale, "Off", "Aus");
  return channel.status === "running" ? text(locale, "Running", "Läuft") : text(locale, "Enabled", "Aktiviert");
}

type DeliveryStatus = { label: string; tone: "neutral" | "info" | "problem" };

const DELIVERY_STATUSES: Record<string, DeliveryStatus> = {
  sent: { label: "Sent", tone: "neutral" },
  pending: { label: "Pending", tone: "info" },
  retrying: { label: "Retrying", tone: "info" },
  failed: { label: "Failed", tone: "problem" },
  dead_letter: { label: "Failed, no more retries", tone: "problem" },
};

const GERMAN_DELIVERY_LABELS: Record<string, string> = {
  sent: "Gesendet",
  pending: "Ausstehend",
  retrying: "Wird erneut versucht",
  failed: "Fehlgeschlagen",
  dead_letter: "Fehlgeschlagen, keine weiteren Versuche",
};

// A delivery status in words with its one state colour; an unknown status reads as words.
export function deliveryStatus(status: string, locale: Locale = "en"): DeliveryStatus {
  const known = DELIVERY_STATUSES[status];
  if (known) return { label: text(locale, known.label, GERMAN_DELIVERY_LABELS[status]), tone: known.tone };
  const words = status.replace(/_/g, " ").trim();
  return { label: words ? words.charAt(0).toUpperCase() + words.slice(1) : text(locale, "Unknown", "Unbekannt"), tone: "neutral" };
}
