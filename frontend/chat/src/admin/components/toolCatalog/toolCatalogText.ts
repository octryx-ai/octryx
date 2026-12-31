// The words of the Tools page in both languages. Tool names, descriptions and connector names are data.
import type { Locale } from "../../../i18n/index";
import type { ToolPolicyFilter, ToolSourceFilter } from "./toolFilters";

const EN = {
  search: "Search tools",
  searchPlaceholder: "Search tools by name, description or connector…",
  filterSource: "Filter tool source",
  filterAvailability: "Filter tool availability",
  tool: "Tool",
  availability: "Availability",
  source: "Source",
  noDescription: "No description",
  noun: "tools",
  searchFilter: (query: string) => `Search “${query}”`,
  noMatch: "No tools match the current search and filters.",
  workflows: "Workflows",
  skills: "Skills",
  toolDescriptions: "Tool descriptions (System prompt texts)",
  builtin: "Built-in",
  core: "Core",
  discoverable: "Discoverable",
  changeOnly: "change modes only",
  planExcluded: "not in plan mode",
  planOnly: "plan mode only",
  sources: {
    all: "All sources",
    core: "Core tools",
    discoverable: "Discoverable (searched on demand)",
    connector: "From a connector",
    mcp: "MCP",
    database: "Database",
  } as Record<ToolSourceFilter, string>,
  policies: {
    all: "Any availability",
    core: "Core only",
    discoverable: "Discoverable only",
    change_only: "Change modes only",
    plan_excluded: "Not in plan mode",
  } as Record<ToolPolicyFilter, string>,
};

export type ToolCatalogWords = typeof EN;

const DE: ToolCatalogWords = {
  search: "Werkzeuge durchsuchen",
  searchPlaceholder: "Werkzeuge nach Name, Beschreibung oder Konnektor suchen…",
  filterSource: "Nach Quelle filtern",
  filterAvailability: "Nach Verfügbarkeit filtern",
  tool: "Werkzeug",
  availability: "Verfügbarkeit",
  source: "Quelle",
  noDescription: "Keine Beschreibung",
  noun: "Werkzeugen",
  searchFilter: (query) => `Suche „${query}“`,
  noMatch: "Kein Werkzeug passt zu Suche und Filtern.",
  workflows: "Workflows",
  skills: "Skills",
  toolDescriptions: "Werkzeugbeschreibungen (Systemanweisungen)",
  builtin: "Integriert",
  core: "Kern",
  discoverable: "Auffindbar",
  changeOnly: "nur in Änderungsmodi",
  planExcluded: "nicht im Planmodus",
  planOnly: "nur im Planmodus",
  sources: {
    all: "Alle Quellen",
    core: "Kernwerkzeuge",
    discoverable: "Auffindbar (Suche bei Bedarf)",
    connector: "Aus einem Konnektor",
    mcp: "MCP",
    database: "Datenbank",
  },
  policies: {
    all: "Jede Verfügbarkeit",
    core: "Nur Kern",
    discoverable: "Nur auffindbare",
    change_only: "Nur in Änderungsmodi",
    plan_excluded: "Nicht im Planmodus",
  },
};

export const toolCatalogWords = (locale: Locale): ToolCatalogWords => (locale === "de" ? DE : EN);
