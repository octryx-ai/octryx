// English and German names of the chat statuses, their filter groups and the known stop causes.
import { text, type Locale } from "../i18n/index";

export type ThreadStatusKind =
  | "approval" | "attention" | "running" | "helpers" | "error" | "turn-stopped" | "stopped" | "done" | "idle";
export type ThreadStatusGroup = "approval" | "attention" | "running" | "problem" | "idle";
export type ThreadStatusFilterValue = "all" | ThreadStatusGroup;

type Entry = readonly [english: string, german: string];

const LABELS: Record<ThreadStatusKind, Entry> = {
  approval: ["Needs approval", "Freigabe nötig"],
  attention: ["Needs you", "Eingabe nötig"],
  helpers: ["Waiting for agents", "Wartet auf Agenten"],
  running: ["Running", "Läuft"],
  error: ["Failed", "Fehlgeschlagen"],
  "turn-stopped": ["Stopped by a check", "Durch Prüfung gestoppt"],
  stopped: ["Stopped", "Gestoppt"],
  done: ["Done", "Fertig"],
  idle: ["Idle", "Inaktiv"],
};

const HINTS: Record<ThreadStatusKind, Entry> = {
  approval: ["Waiting for your approval.", "Eine Freigabe steht aus."],
  attention: ["Waiting for your answer.", "Eine Antwort steht aus."],
  helpers: ["Waiting for helper agents to finish.", "Wartet auf den Abschluss der Teilaufträge."],
  running: ["A turn is in progress.", "Eine Anfrage wird bearbeitet."],
  error: ["The last turn failed.", "Die letzte Anfrage ist fehlgeschlagen."],
  "turn-stopped": [
    "A safety or quality check stopped the last turn.",
    "Eine Sicherheits- oder Qualitätsprüfung hat die letzte Anfrage gestoppt.",
  ],
  stopped: ["The last run was stopped.", "Der letzte Lauf wurde gestoppt."],
  done: ["The last run finished.", "Der letzte Lauf ist abgeschlossen."],
  idle: ["No run is reported.", "Es ist kein Lauf gemeldet."],
};

const FILTERS: Record<ThreadStatusFilterValue, Entry> = {
  all: ["All", "Alle"],
  approval: ["Approval", "Freigabe"],
  attention: ["Needs you", "Eingabe"],
  running: ["Running", "Läuft"],
  problem: ["Problems", "Probleme"],
  idle: ["Idle", "Inaktiv"],
};

const STOP_CAUSES: Record<string, Entry> = {
  agent_reply_not_json: ["reply format not met", "Antwortformat nicht eingehalten"],
  agent_reply_schema_mismatch: ["reply format not met", "Antwortformat nicht eingehalten"],
  agent_reply_contract_invalid: ["reply format not valid", "Antwortformat ungültig"],
  answer_evidence_uncited: ["evidence check", "Belegprüfung"],
  answer_evidence_invented_url: ["evidence check", "Belegprüfung"],
  step_tool_required: ["step check", "Schrittprüfung"],
  step_stalled: ["step check", "Schrittprüfung"],
};

export const threadStatusLabel = (kind: ThreadStatusKind, locale: Locale) => text(locale, ...LABELS[kind]);
export const threadStatusHint = (kind: ThreadStatusKind, locale: Locale) => text(locale, ...HINTS[kind]);
export const threadStatusFilterLabel = (value: ThreadStatusFilterValue, locale: Locale) => text(locale, ...FILTERS[value]);

/** An unknown or missing stop reason never gets a guessed cause. */
export function threadStopText(stopReason: unknown, locale: Locale): string {
  const cause = typeof stopReason === "string" && Object.prototype.hasOwnProperty.call(STOP_CAUSES, stopReason)
    ? text(locale, ...STOP_CAUSES[stopReason])
    : null;
  return cause
    ? text(locale, `Last turn stopped: ${cause}`, `Letzte Anfrage gestoppt: ${cause}`)
    : text(locale, "Last turn stopped by a safety or quality check",
      "Letzte Anfrage durch eine Sicherheits- oder Qualitätsprüfung gestoppt");
}

export function emptyStatusFilterText(filter: ThreadStatusFilterValue, locale: Locale): string {
  const name = threadStatusFilterLabel(filter, locale);
  return text(locale, `No loaded chat matches the status “${name}”.`, `Kein geladener Chat hat den Status „${name}“.`);
}
