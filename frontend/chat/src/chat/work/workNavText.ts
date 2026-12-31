import { writeback } from "../../providers/workNavigation";
import type { Locale } from "../../i18n/index";
import type { CodingNavKey } from "../coding/codingNav";
import type { WorkAreaEntry } from "./workAreaMenu";
import type { WorkNavItem } from "./WorkNav";
import type { WorkNavKey } from "./workTypes";

// English stays in workAreaMenu.ts and WorkNav.tsx; an entry without a German name keeps its English one.
const GROUPS_DE: Record<string, string> = { Plan: "Planen", Deliver: "Umsetzen", Configure: "Konfigurieren" };

const ENTRIES_DE: Record<string, string> = {
  "work:board": "Vorgänge",
  "work:changePlans": "Pläne",
  "work:runs": "Läufe",
  "work:epics": "Epics",
  "work:flows": "Flows",
  "work:intake": "Eingang",
  "work:writeback": writeback?.label.de ?? "Zurückschreiben",
  "coding:map": "Codekarte",
  "coding:pipelines": "Bereitstellung",
  "coding:sessions": "Coding-Sitzungen",
  "coding:repositories": "Repositorys",
  "coding:rules": "Coding-Regeln",
};

const PURPOSES_DE: Record<WorkNavKey, string> = {
  runs: "Was auf Sie wartet, danach jeder Lauf mit Schritt, Ergebnis und Kosten.",
  epics: "Die Storys eines Epics nach Fortschritt: erledigt, in Prüfung, in Arbeit, offen.",
  flows: "Wiederkehrende Briefings für das Team nach Zeitplan, mit Läufen und Kosten.",
  board: "Die Vorgänge des Workspace, vom Eingang bis zur Erledigung.",
  changePlans: "Änderungspläne für Vorgänge und die Pläne, die auf Prüfung warten.",
  intake: "Welche Vorgänge wann importiert und wie ihre Status zugeordnet werden.",
  writeback: writeback?.purpose.de ?? "",
};

const CODING_PURPOSES_DE: Record<CodingNavKey, string> = {
  sessions: "Coding-Sitzungen, vom Plan bis zur Prüfung.",
  map: "Verfolge Abhängigkeiten über Repositorys hinweg.",
  repositories: "Alle Repositorys des Arbeitsbereichs: Quelle, Branch, Coding-Einrichtung und Läufe.",
  pipelines: "Die Schritte und Prüfungen, die jede Coding-Sitzung durchläuft.",
  rules: "Alles, was den Coding-Agenten in diesem Arbeitsbereich einschränkt.",
};

export function codingPurposeText(locale: Locale, item: { key: CodingNavKey; purpose: string }): string {
  return locale === "de" ? CODING_PURPOSES_DE[item.key] : item.purpose;
}

export function workGroupText(locale: Locale, group: string): string {
  return locale === "de" ? GROUPS_DE[group] ?? group : group;
}

export function workEntryText(locale: Locale, entry: Pick<WorkAreaEntry, "host" | "key" | "label">): string {
  return locale === "de" ? ENTRIES_DE[`${entry.host}:${entry.key}`] ?? entry.label : entry.label;
}

export function workPageText(locale: Locale, item: WorkNavItem): { label: string; purpose: string } {
  return {
    label: workEntryText(locale, { host: "work", key: item.key, label: item.label }),
    purpose: locale === "de" ? PURPOSES_DE[item.key] : item.purpose,
  };
}
