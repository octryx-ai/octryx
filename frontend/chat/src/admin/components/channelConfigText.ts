// Display words of the channel configuration form. Field names and option values are wire keys: they are only read here,
// and one without a German entry shows as it does in English.
import { text, type Locale } from "../../i18n/index";

const GERMAN_FIELD_LABELS: Record<string, string> = {
  access_token: "Zugriffstoken",
  allow_from: "Zugelassene Absender",
  allowFrom: "Zugelassene Absender",
  allowed_roles: "Zugelassene Rollen",
  allowed_users: "Zugelassene Benutzer",
  app_id: "App-ID",
  app_password: "App-Passwort",
  auditEnabled: "Audit-Protokollierung",
  bot_token: "Bot-Token",
  call_agent_enabled_tools: "Tools des Anruf-Agenten",
  call_agent_llm_model: "Sprachmodell des Anruf-Agenten",
  call_agent_max_tool_calls: "Maximale Tool-Aufrufe des Anruf-Agenten",
  call_agent_system_prompt: "System-Prompt des Anruf-Agenten",
  call_agent_thinking_message: "Wartemeldung des Anruf-Agenten",
  call_require_wake_word: "Aktivierungswort erforderlich",
  call_wake_words: "Aktivierungswörter",
  calling_enabled: "Anrufe aktiviert",
  calling_mode: "Anrufmodus",
  calling_public_ws_url: "Öffentliche WebSocket-URL für Anrufe",
  default_target: "Standardziel",
  dev_mode: "Entwicklungsmodus",
  device_name: "Gerätename",
  dm_policy: "Richtlinie für Direktnachrichten",
  dmPolicy: "Richtlinie für Direktnachrichten",
  from_address: "Absenderadresse",
  homeserver: "Homeserver",
  imap_enabled: "IMAP aktiviert",
  imap_folder: "IMAP-Ordner",
  imap_host: "IMAP-Server",
  imap_password: "IMAP-Passwort",
  imap_port: "IMAP-Port",
  imap_username: "IMAP-Benutzername",
  password: "Passwort",
  poll_interval: "Abfrageintervall",
  polling_interval: "Abfrageintervall",
  require_mention: "Erwähnung erforderlich",
  requireMention: "Erwähnung erforderlich",
  require_registered_user: "Registrierter Benutzer erforderlich",
  sender_mappings: "Absenderzuordnungen",
  signing_secret: "Signaturgeheimnis",
  smtp_host: "SMTP-Server",
  smtp_password: "SMTP-Passwort",
  smtp_port: "SMTP-Port",
  smtp_use_tls: "TLS für SMTP verwenden",
  smtp_username: "SMTP-Benutzername",
  sync_timeout: "Zeitlimit für die Synchronisierung",
  tenant_id: "Mandanten-ID",
  thread_followup_policy: "Richtlinie für Folgenachrichten",
  username: "Benutzername",
};

const GERMAN_DM_POLICIES: Record<string, string> = {
  open: "Offen",
  allowlist: "Nur zugelassene Absender",
  disabled: "Deaktiviert",
  pairing: "Kopplung",
};

const GERMAN_OPTION_LABELS: Record<string, Record<string, string>> = {
  dm_policy: GERMAN_DM_POLICIES,
  dmPolicy: GERMAN_DM_POLICIES,
  thread_followup_policy: {
    mention_every_message: "Erwähnung in jeder Nachricht",
    mention_once_per_thread: "Eine Erwähnung pro Unterhaltung",
  },
  calling_mode: {
    call_proxy: "Anruf-Proxy",
    graph_recording: "Graph-Aufzeichnung (experimentell)",
  },
};

function wordOf(words: Record<string, string> | undefined, key: string, fallback: string): string {
  return words && Object.hasOwn(words, key) ? words[key] : fallback;
}

export function channelFieldLabel(name: string, locale: Locale): string {
  const english = name.replace(/_/g, " ").replace(/\b\w/g, (char) => char.toUpperCase());
  return text(locale, english, wordOf(GERMAN_FIELD_LABELS, name, english));
}

/** The words of a select option; its value stays the wire key. */
export function channelOptionLabel(fieldName: string, option: string, locale: Locale): string {
  const words = Object.hasOwn(GERMAN_OPTION_LABELS, fieldName) ? GERMAN_OPTION_LABELS[fieldName] : undefined;
  return text(locale, option, wordOf(words, option, option));
}
