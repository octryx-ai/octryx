import { adminLabel } from "./adminLabels";
import { text, type Locale } from "../../i18n/index";
import type { AdminTab } from "../governance/adminPanelTypes.governance";
import type { getAdminAreaTabGroups } from "./adminPanelAreaTabGroups";
import { ADMIN_AREA_CONFIGS, resolveAdminAreaTabLabel, type AdminAreaKey } from "./adminPanelAreas";

const GERMAN_AREAS: Partial<Record<AdminAreaKey, { title: string; section: string }>> = {
  admin: { title: "Verwaltung", section: "Plattform" },
  knowledge: { title: "Wissen", section: "Arbeitsbereich" },
  operations: { title: "Betrieb", section: "Betrieb" },
  agents: { title: "Agenten", section: "Agentenkoordination" },
  workflows: { title: "Workflows", section: "Workflow-Gestaltung" },
};

const GERMAN_GROUPS: Readonly<Record<string, string>> = {
  Clients: "Clients", Governance: "Governance", Build: "Erstellen", Reference: "Referenz", Design: "Gestaltung",
};

const GERMAN_TABS: Partial<Record<AdminTab, string>> = {
  agents: "Agenten",
  instructions: "Anweisungen",
  skills: "Skills",
  effectiveSetup: "Wirksame Einrichtung",
  toolCatalog: "Werkzeuge",
  workflowList: "Workflows",
  workflowChecks: "Workflows · Prüfergebnisse",
  workflowDesigner: "Workflow-Designer",
};

const GERMAN_PURPOSES: Partial<Record<AdminTab, string>> = {
  adminProblems: "Probleme der Plattform und wo sie sich beheben lassen.",
  restApiCalls: "Wer welche REST-API mit welchen Rechten aufgerufen hat und was zurückkam.",
  observabilityOverview: "Was Aufmerksamkeit braucht und wie es der Plattform geht.",
  operationsLive: "Was gerade wo läuft, was es kostet, worauf es wartet und was feststeckt.",
  operationsCosts: "Was die Läufe eines Zeitraums gekostet und geliefert haben, je Workflow, Vorgang, Lauf oder Person.",
  observabilityHealth: "Der Zustand von allem, was ausfallen kann.",
  observabilityRuns: "Was Agenten ausgeführt haben, Schritt für Schritt.",
  observabilityDecisions: "Was erlaubt, verweigert oder genehmigt wurde und warum.",
  observabilityAudit: "Wer was an den Einstellungen der Plattform geändert hat.",
  complianceAudit: "Compliance-Einträge: wer was an welcher Ressource getan hat und mit welchem Ergebnis.",
  usage: "Nutzung und geschätzte Kosten der Agentenläufe.",
  researchPolicies: "Recherchetiefe und das Standardprofil pro Arbeitsbereich.",
  schedulers: "Aufgaben, die nach Zeitplan laufen.",
  tasks: "Aktionen, die Agenten und Zeitpläne ausführen können.",
  agents: "Die Agenten des Workspace, ihre Schritte und was sie dürfen.",
  instructions: "Dauerhafte Anweisungen, die Agenten vor jeder Antwort lesen.",
  skills: "Skills, die Agenten nutzen können, mit ihren Versionen und wo sie verfügbar sind.",
  effectiveSetup: "Alles, was ein Durchlauf erhalten hat: Prompts, Regeln, Werkzeuge und Kontext.",
  toolCatalog: "Jedes Werkzeug, das Agenten nutzen können, und was es tut.",
  workflowList: "Die Workflows, die Agenten ausführen, Schritt für Schritt.",
  workflowChecks: "Ergebnisse der Prüfungen, die am Ende jedes Durchlaufs laufen.",
  workflowDesigner: "Einen Workflow Baustein für Baustein zeichnen, als Entwurf speichern und veröffentlichen.",
};

// Only these areas are translated here; the pages of the others keep their English navigation.
const isTranslated = (area: AdminAreaKey) => area in GERMAN_AREAS;

export function areaTitle(locale: Locale, area: AdminAreaKey): string {
  const { title } = ADMIN_AREA_CONFIGS[area];
  return text(locale, title, GERMAN_AREAS[area]?.title ?? title);
}

export function areaSectionLabel(locale: Locale, area: AdminAreaKey): string {
  const { sectionLabel } = ADMIN_AREA_CONFIGS[area];
  return text(locale, sectionLabel, GERMAN_AREAS[area]?.section ?? sectionLabel);
}

export function navGroupLabel(locale: Locale, label: string): string {
  return text(locale, label, GERMAN_GROUPS[label] ?? adminLabel(locale, label));
}

export function navTabLabel(locale: Locale, tab: AdminTab, label: string): string {
  return text(locale, label, GERMAN_TABS[tab] ?? adminLabel(locale, label));
}

/** The name of an area's page in the header, or null for a page the area does not list. */
export function areaTabLabel(locale: Locale, area: AdminAreaKey, tab: AdminTab): string | null {
  const label = resolveAdminAreaTabLabel(area, tab);
  return label && isTranslated(area) ? navTabLabel(locale, tab, label) : label;
}

export function tabPurpose(locale: Locale, tab: AdminTab, purpose: string | undefined): string | undefined {
  return purpose && text(locale, purpose, GERMAN_PURPOSES[tab] ?? purpose);
}

export function localizedTabGroups(locale: Locale, area: AdminAreaKey, groups: ReturnType<typeof getAdminAreaTabGroups>) {
  if (!isTranslated(area)) return groups;
  return groups.map((group) => ({
    label: group.label,
    tabs: group.tabs.map((entry) => ({ ...entry, label: navTabLabel(locale, entry.id, entry.label) })),
  }));
}
