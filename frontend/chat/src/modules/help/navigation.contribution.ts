import type { NavigationContribution } from "../../features/extensions/pageFinderContract";

export const contribution: NavigationContribution = {
  id: "help.navigation", version: 1, slot: "workspace.navigation",
  pages: [
    { id: "help.setup", area: "help", params: {}, label: { en: "Setup steps", de: "Einrichtungsschritte" },
      keywords: { en: ["guide", "help", "getting started"], de: ["Anleitung", "Hilfe", "erste Schritte"] } },
  ],
};
