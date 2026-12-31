// English and German text of the empty chat. The English guidance and its rules live in chatOnboarding.ts.
import { text, type Locale } from "../i18n/index";
import { TEXT_ONLY_AGENT_HINT, agentAvailabilityNotice, workspaceHint, workspaceHintSubject } from "./chatOnboarding";

export function emptyStateCopy(locale: Locale) {
  const t = (english: string, german: string) => text(locale, english, german);
  return {
    agent: (name: string) => t(`Agent: ${name}.`, `Agent: ${name}.`),
    textOnly: t(
      TEXT_ONLY_AGENT_HINT,
      "Dieser Agent arbeitet nur mit dem, was im Chat steht: Er kann keine Dokumente, Repositorys oder verbundenen Tools öffnen. Bitte den Text einfügen, mit dem er arbeiten soll.",
    ),
  };
}

export function agentAvailabilityText(availability: string, agentName: string, locale: Locale): string {
  const english = agentAvailabilityNotice(availability, agentName);
  if (!english) return "";
  return text(locale, english, availability === "inactive"
    ? `${agentName || "Der Agent dieses Chats"} ist inaktiv und muss wieder aktiviert werden, bevor neue Anfragen möglich sind.`
    : "Der Agent dieses Chats ist nicht mehr verfügbar. Bitte einen neuen Chat beginnen oder einen anderen Agenten wählen.");
}

function workspaceHintDe(projectName: string, projectId: string): string {
  const subject = workspaceHintSubject(projectName, projectId);
  if (subject.kind === "selected") return "";
  const choose = "Kein Arbeitsbereich ausgewählt. In der Arbeitsbereich-Auswahl einen wählen, um dessen Dokumente, Repositorys und verbundene Tools zu nutzen.";
  return subject.kind === "global"
    ? `${choose} Ohne Arbeitsbereich sind nur die für globale Chats erlaubten Funktionen verfügbar.`
    : choose;
}

export function workspaceHintText(projectName: string, projectId: string, locale: Locale): string {
  return text(locale, workspaceHint(projectName, projectId), workspaceHintDe(projectName, projectId));
}
