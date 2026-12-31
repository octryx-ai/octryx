import { intakeNames, writeback } from "../../providers/workNavigation";
import type { NavigationContribution } from "../../features/extensions/pageFinderContract";

export const contribution: NavigationContribution = {
  id: "work.navigation", version: 1, slot: "workspace.navigation",
  pages: [
    { id: "work.board", area: "work", params: { work_view: "board" }, label: { en: "Work item board", de: "Board der Arbeitselemente" },
      keywords: { en: ["work items", "tickets", "tasks", "issues"], de: ["Aufgaben", "Tickets", "Vorgänge"] } },
    { id: "work.table", area: "work", params: { work_view: "table" }, label: { en: "Work item table", de: "Tabelle der Arbeitselemente" },
      keywords: { en: ["work items", "tickets", "tasks", "list"], de: ["Aufgaben", "Tickets", "Vorgänge", "Liste"] } },
    { id: "work.plans", area: "work", params: { work_view: "plans" }, label: { en: "Plans", de: "Pläne" },
      keywords: { en: ["change plans", "implementation"], de: ["Änderungspläne", "Umsetzung"] } },
    { id: "work.reviews", area: "work", params: { work_view: "reviews" }, label: { en: "Plans to review", de: "Pläne zur Prüfung" },
      keywords: { en: ["approve", "approval"], de: ["freigeben", "Freigabe"] } },
    { id: "work.runs", area: "work", params: { work_view: "runs" }, label: { en: "Runs", de: "Läufe" },
      keywords: { en: ["workflow runs", "progress", "waiting for me"], de: ["Workflow-Läufe", "Fortschritt", "wartet auf mich"] } },
    { id: "work.epics", area: "work", params: { work_view: "epics" }, label: { en: "Epics", de: "Epics" },
      keywords: { en: ["outcomes", "trends", "progress"], de: ["Ergebnisse", "Trends", "Fortschritt"] } },
    { id: "work.flows", area: "work", params: { work_view: "flows" }, label: { en: "Flows", de: "Abläufe" },
      keywords: { en: ["workflow", "process"], de: ["Workflow", "Prozess"] } },
    { id: "work.intake", area: "work", params: { work_view: "intake" }, label: { en: "Intake", de: "Eingang" },
      keywords: { en: ["import work items", "synchronize", ...intakeNames], de: ["Arbeitselemente importieren", "synchronisieren", ...intakeNames] } },
    ...(writeback ? [{
      id: "work.writeback", area: "work" as const, params: { work_view: "writeback" },
      label: writeback.label, keywords: writeback.keywords,
    }] : []),
  ],
};
