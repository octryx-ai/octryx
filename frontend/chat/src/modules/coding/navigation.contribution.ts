import type { NavigationContribution } from "../../features/extensions/pageFinderContract";

export const contribution: NavigationContribution = {
  id: "coding.navigation", version: 1, slot: "workspace.navigation",
  pages: [
    { id: "coding.map", area: "coding", params: { coding_view: "map" },
      label: { en: "Code map", de: "Codekarte" },
      keywords: { en: ["impact", "dependencies", "graph"], de: ["Auswirkungen", "Abhängigkeiten", "Graph"] } },
    { id: "coding.repositories", area: "coding", params: { coding_view: "repositories" },
      label: { en: "Repositories", de: "Repositorys" },
      keywords: { en: ["code", "git", "branch", "source"], de: ["Code", "Git", "Branch", "Quellcode"] } },
    { id: "coding.sessions", area: "coding", params: { coding_view: "sessions" },
      label: { en: "Coding sessions", de: "Coding-Sitzungen" },
      keywords: { en: ["code", "pull request", "review"], de: ["Code", "Pull Request", "Review"] } },
    { id: "coding.pipeline", area: "coding", params: { coding_view: "delivery_pipeline" },
      label: { en: "Delivery pipeline", de: "Auslieferungspipeline" },
      keywords: { en: ["checks", "steps", "pipelines", "tests"], de: ["Prüfungen", "Schritte", "Pipelines", "Tests"] } },
    { id: "coding.rules", area: "coding", params: { coding_view: "rules" },
      label: { en: "Coding rules", de: "Coding-Regeln" },
      keywords: { en: ["effective rules", "limits", "governance"], de: ["wirksame Regeln", "Grenzen", "Governance"] } },
    { id: "coding.engineering", area: "coding", params: { coding_view: "knowledge" },
      label: { en: "Manage coding knowledge", de: "Coding-Wissen verwalten" },
      keywords: { en: ["Engineering knowledge", "technical"], de: ["Engineering-Wissen", "Technik"] } },
  ],
};
