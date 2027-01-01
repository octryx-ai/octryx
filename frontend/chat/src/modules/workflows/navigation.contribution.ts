import type { NavigationContribution } from "../../features/extensions/pageFinderContract";

export const contribution: NavigationContribution = {
  id: "workflows.navigation", version: 1, slot: "workspace.navigation",
  pages: [
    { id: "workflows.list", area: "workflows", params: { tab: "workflowList" },
      label: { en: "Manage workflows", de: "Workflows verwalten" },
      keywords: { en: ["designer", "build", "process", "checks"], de: ["Designer", "erstellen", "Prozess", "Prüfungen"] } },
    { id: "workflows.schedules", area: "workflows", params: { tab: "schedulers" }, label: { en: "Schedule automated work", de: "Automatische Arbeit planen" },
      keywords: { en: ["Schedules", "automation", "cron", "recurring"], de: ["Zeitpläne", "Automatisierung", "Cron", "wiederkehrend"] } },
    { id: "workflows.actions", area: "workflows", params: { tab: "tasks" },
      label: { en: "Define reusable actions", de: "Wiederverwendbare Aktionen festlegen" },
      keywords: { en: ["Scheduled actions", "automation", "jobs"], de: ["Geplante Aktionen", "Automatisierung", "Jobs"] } },
  ],
};
