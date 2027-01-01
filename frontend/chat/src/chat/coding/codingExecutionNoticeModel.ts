import type { Locale } from "../../i18n/index";

export type BlockedExecution = {
  blockers: Array<Record<string, unknown>>;
  reason?: string;
  source_key: string;
};

// The notice keeps what the server answered, so its words follow the shown language.
export type CodingExecutionNoticeData = {
  title: string;
  blocked: BlockedExecution;
  workUrl?: string;
  codingUrl?: string;
};

function blockerCode(result: BlockedExecution): string {
  const code = (result.blockers[0] || {}).code;
  return typeof code === "string" ? code : "";
}

export function blockedExecutionMessage(result: BlockedExecution, locale: Locale = "en"): string {
  if (locale === "de") return blockedExecutionGerman(result);
  const code = blockerCode(result);
  if (code === "source_changed_after_plan") {
    return `${result.source_key} changed after the approved Work Plan. No chat session was created; generate a new Work Plan from the latest source evidence before starting the agent.`;
  }
  if (code) {
    return `${result.source_key} failed coding preflight with blocker ${code}. No chat session was created; review the Work Item and resolve the blocker before starting the agent.`;
  }
  return `${result.source_key} failed coding preflight${
    result.reason ? ` (${result.reason})` : ""
  }. No chat session was created; review the Work Item before starting the agent.`;
}

function blockedExecutionGerman(result: BlockedExecution): string {
  const code = blockerCode(result);
  if (code === "source_changed_after_plan") {
    return `${result.source_key} wurde nach der Planfreigabe geändert. Es wurde keine Chat-Sitzung erstellt; erstellen Sie einen neuen Änderungsplan aus dem aktuellen Stand der Quelle, bevor Sie den Agenten starten.`;
  }
  if (code) {
    return `${result.source_key} hat die Coding-Vorprüfung wegen des Hindernisses ${code} nicht bestanden. Es wurde keine Chat-Sitzung erstellt; prüfen Sie den Vorgang und beheben Sie das Hindernis, bevor Sie den Agenten starten.`;
  }
  return `${result.source_key} hat die Coding-Vorprüfung nicht bestanden${
    result.reason ? ` (${result.reason})` : ""
  }. Es wurde keine Chat-Sitzung erstellt; prüfen Sie den Vorgang, bevor Sie den Agenten starten.`;
}
