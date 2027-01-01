import type { WorkspaceArea } from "../features/workspace/workspaceAreas";

/** The names of the areas in both interface languages; search matches either one, whatever language is shown. */
export const AREA_LABELS: Readonly<Record<WorkspaceArea, Readonly<{ en: string; de: string }>>> = {
  chat: { en: "Chat", de: "Chat" },
  knowledge: { en: "Knowledge", de: "Wissen" },
  work: { en: "Work", de: "Arbeit" },
  coding: { en: "Coding", de: "Coding" },
  agents: { en: "Agents", de: "Agenten" },
  workflows: { en: "Workflows", de: "Workflows" },
  operations: { en: "Operations", de: "Betrieb" },
  admin: { en: "Admin", de: "Administration" },
  personal: { en: "My settings", de: "Meine Einstellungen" },
  help: { en: "Setup guide", de: "Einrichtungsanleitung" },
};
