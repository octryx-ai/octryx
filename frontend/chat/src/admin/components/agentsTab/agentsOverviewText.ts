// The words of the Agents list in both languages. Agent names, descriptions and workflow keys are data.
import type { Locale } from "../../../i18n/index";

const EN = {
  search: "Search agents",
  anyCapability: "Any capability",
  newAgent: "New agent",
  agent: "Agent",
  ceiling: "Capability ceiling",
  ceilingShort: "Ceiling",
  defaultWorkflow: "Default workflow",
  scope: "Scope",
  used: "Used",
  usedDays: (days: number) => `Used (${days} d)`,
  status: "Status",
  noPage: "No settings page",
  automatic: "Automatic",
  builtin: "Built-in",
  global: "Global",
  unknownWorkspace: "Unknown Workspace",
  active: "Active",
  draft: "Draft",
  noun: "agents",
  searchFilter: (query: string) => `Search “${query}”`,
  noMatch: "No agent matches this search.",
  requestFailed: "the request failed.",
  overviewProblem: (reason: string) => `Usage and part of the built-in agents could not be loaded: ${reason}`,
};

export type AgentsWords = typeof EN;

const DE: AgentsWords = {
  search: "Agenten durchsuchen",
  anyCapability: "Alle Fähigkeiten",
  newAgent: "Neuer Agent",
  agent: "Agent",
  ceiling: "Fähigkeitsgrenze",
  ceilingShort: "Grenze",
  defaultWorkflow: "Standard-Workflow",
  scope: "Geltungsbereich",
  used: "Genutzt",
  usedDays: (days) => `Genutzt (${days} T.)`,
  status: "Status",
  noPage: "Keine Einstellungsseite",
  automatic: "Automatisch",
  builtin: "Integriert",
  global: "Global",
  unknownWorkspace: "Unbekannter Arbeitsbereich",
  active: "Aktiv",
  draft: "Entwurf",
  noun: "Agenten",
  searchFilter: (query) => `Suche „${query}“`,
  noMatch: "Kein Agent passt zu dieser Suche.",
  requestFailed: "Die Anfrage ist fehlgeschlagen.",
  overviewProblem: (reason) => `Die Nutzung und ein Teil der integrierten Agenten konnten nicht geladen werden: ${reason}`,
};

export const agentsWords = (locale: Locale): AgentsWords => (locale === "de" ? DE : EN);
