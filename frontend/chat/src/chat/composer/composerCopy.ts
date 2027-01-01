// English and German text of the message entry: field, actions, send/stop, popups, attachments and agent chip.
import { text, type Locale } from "../../i18n/index";

const COMMAND_DESCRIPTIONS_DE: Record<string, string> = {
  "generate-task-from-chat": "Eine Aufgabendefinition aus diesem Gespräch erzeugen",
  "generate-workflow": "Einen Workflow-Entwurf aus diesem Gespräch erzeugen",
};

export function composerCopy(locale: Locale) {
  const t = (english: string, german: string) => text(locale, english, german);
  return {
    message: t("Message Octryx", "Nachricht an Octryx"),
    placeholder: t(
      "Message Octryx… Use / for commands, @ to mention people, tools, or files.",
      "Nachricht an Octryx… / für Befehle, @ für Personen, Tools oder Dateien.",
    ),
    placeholderShort: t("Message Octryx…", "Nachricht an Octryx…"),
    placeholderArchived: t("Restore this thread in Settings", "Diesen Chat in den Einstellungen wiederherstellen"),
    context: t("Message context", "Kontext der Nachricht"),

    actions: t("Message actions", "Nachrichtenaktionen"),
    attach: t("Attach files", "Dateien anhängen"),
    mention: t("Mention agent or file", "Agent oder Datei erwähnen"),
    voice: t("Voice input", "Spracheingabe"),
    voiceHint: t("Voice input (Whisper / Browser)", "Spracheingabe (Whisper / Browser)"),
    voiceStop: t("Stop voice recording", "Sprachaufnahme beenden"),
    voiceStopHint: t("Click to stop recording", "Klicken, um die Aufnahme zu beenden"),
    insertCommand: t("Insert slash command", "Befehl mit / einfügen"),

    send: t("Send message", "Nachricht senden"),
    stop: t("Stop run", "Lauf stoppen"),
    sending: t("Sending…", "Wird gesendet…"),
    sendArchived: t("Restore this thread to send a message", "Diesen Chat wiederherstellen, um eine Nachricht zu senden"),
    sendUploading: t("Wait for the upload to finish", "Warten, bis das Hochladen abgeschlossen ist"),
    sendEmpty: t("Write a message or attach a file to send", "Zum Senden eine Nachricht schreiben oder eine Datei anhängen"),
    runActive: t("Run active", "Lauf aktiv"),
    voiceEnabled: t("Voice enabled", "Sprachausgabe aktiv"),

    commands: t("Commands", "Befehle"),
    commandsHint: t("Run directly", "Direkt ausführen"),
    noCommand: t("No command matches", "Kein passender Befehl"),
    noCommandHint: t("Try a different slash keyword.", "Ein anderes Stichwort nach / versuchen."),
    commandDescription: (name: string, english: string) => t(english, COMMAND_DESCRIPTIONS_DE[name] ?? english),
    agents: t("Agents", "Agenten"),
    agentsHint: t("Mention in message", "In der Nachricht erwähnen"),
    otherAgents: t("Other agents", "Weitere Agenten"),

    attachments: t("Attachments", "Anhänge"),
    uploading: t("Uploading attachments…", "Anhänge werden hochgeladen…"),
    remove: t("Remove", "Entfernen"),
    removeFile: (name: string) => t(`Remove ${name}`, `${name} entfernen`),

    agentSelected: t("Sent with your next message", "Wird mit der nächsten Nachricht gesendet"),
    agentBound: t("This chat's agent for the next message", "Agent dieses Chats für die nächste Nachricht"),
    agentLatest: t("Agent of the latest turn in this chat", "Agent der letzten Antwort in diesem Chat"),
    latestTurn: t("Latest turn", "Letzte Antwort"),
    inactive: t("inactive", "inaktiv"),
    clearAgent: t("Clear selected agent", "Ausgewählten Agenten entfernen"),
    agentUnavailable: t("Agent unavailable", "Agent nicht verfügbar"),
  };
}

export type ComposerCopy = ReturnType<typeof composerCopy>;
