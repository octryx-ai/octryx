import type { NavigationContribution } from "../../features/extensions/pageFinderContract";

export const contribution: NavigationContribution = {
  id: "chat.navigation", version: 1, slot: "workspace.navigation",
  pages: [
    { id: "chat.conversations", area: "chat", params: {}, label: { en: "Conversations", de: "Unterhaltungen" },
      keywords: { en: ["chat", "messages", "ask", "threads"], de: ["Chat", "Nachrichten", "fragen", "Verlauf"] } },
  ],
};
