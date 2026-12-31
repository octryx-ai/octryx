import type { NavigationContribution } from "../../features/extensions/pageFinderContract";

export const contribution: NavigationContribution = {
  id: "agents.navigation", version: 1, slot: "workspace.navigation",
  pages: [
    { id: "agents.clients", area: "agents", params: { agents_view: "clients" },
      label: { en: "Connected clients", de: "Verbundene Clients" },
      keywords: { en: ["agents", "presence", "online"], de: ["Agenten", "Präsenz", "online"] } },
    { id: "agents.install", area: "agents", params: { agents_view: "install" },
      label: { en: "Install octryx-claude", de: "octryx-claude installieren" },
      keywords: { en: ["launcher", "download", "client", "Codex"], de: ["Launcher", "herunterladen", "Client", "Codex"] } },
    { id: "agents.classification", area: "agents", params: { agents_view: "classification" },
      label: { en: "Seats & data classification", de: "Seats & Datenklassifizierung" },
      keywords: { en: ["license", "sensitivity"], de: ["Lizenz", "Vertraulichkeit"] } },
    { id: "agents.policy", area: "agents", params: { agents_view: "policy" },
      label: { en: "Agent policy", de: "Agentenrichtlinie" },
      keywords: { en: ["governance", "rules", "allowed"], de: ["Governance", "Regeln", "erlaubt"] } },
    { id: "agents.builder", area: "agents", params: { tab: "agents" },
      label: { en: "Manage agents", de: "Agenten verwalten" },
      keywords: { en: ["build", "create", "configure"], de: ["erstellen", "bauen", "konfigurieren"] } },
    { id: "agents.skills", area: "agents", params: { tab: "skills" },
      label: { en: "Skills", de: "Skills" },
      keywords: { en: ["abilities", "agents"], de: ["Fähigkeiten", "Agenten"] } },
    { id: "agents.tools", area: "agents", params: { tab: "toolCatalog" },
      label: { en: "Tool catalog", de: "Werkzeugkatalog" },
      keywords: { en: ["tools", "reference"], de: ["Tools", "Werkzeuge", "Referenz"] } },
  ],
};
