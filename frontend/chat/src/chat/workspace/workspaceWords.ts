import { formatLocaleNumber, text, type Locale } from "../../i18n/index";

export function workspaceWords(locale: Locale) {
  const say = (english: string, german: string) => text(locale, english, german);
  return {
    workspace: say("Workspace", "Arbeitsbereich"),
    noWorkspace: say("No workspace", "Kein Arbeitsbereich"),
    choose: say("Choose a workspace", "Arbeitsbereich auswählen"),
    search: say("Search workspaces", "Arbeitsbereiche suchen"),
    noMatch: say("No matching workspaces", "Keine passenden Arbeitsbereiche"),
    home: say("Workspace home", "Startseite des Arbeitsbereichs"),
    recentIn: (name: string) => say(`Recent in ${name}`, `Zuletzt in ${name}`),
    noConversations: say("No recent conversations in this workspace.", "Keine aktuellen Unterhaltungen in diesem Arbeitsbereich."),
    untitled: say("Untitled conversation", "Unterhaltung ohne Titel"),
    unavailable: say("Workspace unavailable", "Arbeitsbereich nicht verfügbar"),
    noAccess: say("This workspace is unavailable or you do not have access.",
      "Dieser Arbeitsbereich ist nicht verfügbar oder der Zugriff fehlt."),
    privateWorkspace: say("Private workspace", "Privater Arbeitsbereich"),
    sharedWorkspace: say("Shared workspace", "Gemeinsamer Arbeitsbereich"),
    conversationCount: (count: number) => {
      const shown = formatLocaleNumber(locale, count);
      return count === 1 ? say("1 conversation", "1 Unterhaltung") : say(`${shown} conversations`, `${shown} Unterhaltungen`);
    },
    close: (title: string) => say(`Close ${title}`, `${title} schließen`),
    shortcuts: say("Workspace shortcuts", "Schnellzugriffe des Arbeitsbereichs"),
    knowledge: say("Knowledge", "Wissen"),
    workItems: say("Work items", "Arbeitsaufgaben"),
    agents: say("Agents", "Agenten"),
    settings: say("Settings", "Einstellungen"),
    copyLink: say("Copy workspace link", "Link zum Arbeitsbereich kopieren"),
    linkCopied: say("Link copied", "Link kopiert"),
    copyManually: say("Copy this link manually:", "Diesen Link manuell kopieren:"),
  };
}

export type WorkspaceWords = ReturnType<typeof workspaceWords>;
