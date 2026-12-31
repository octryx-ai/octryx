import type { AdminTab } from "../../features/governance/adminPanelTypes.governance";
import type { AgentsNavKey } from "./AgentsAreaNav";

/** `host` says which component shows the page: the Agents area itself, or the admin panel with its builder pages. */
export type AgentsAreaEntry = { label: string; de: string; group: string } & (
  | { host: "agents"; key: AgentsNavKey }
  | { host: "builder"; tab: AdminTab }
);

// The member pages come first: the admin panel lists them above its own groups, so both sides show the same order.
export const AGENTS_AREA_ENTRIES: AgentsAreaEntry[] = [
  { host: "agents", key: "clients", label: "Connected clients", de: "Verbundene Clients", group: "Clients" },
  { host: "agents", key: "install", label: "Install octryx-claude", de: "octryx-claude installieren", group: "Clients" },
  { host: "agents", key: "classification", label: "Seats & data classification", de: "Seats & Datenklassifizierung",
    group: "Governance" },
  { host: "agents", key: "policy", label: "Policy", de: "Richtlinie", group: "Governance" },
  { host: "builder", tab: "agents", label: "Agents", de: "Agenten", group: "Build" },
  { host: "builder", tab: "skills", label: "Skills", de: "Skills", group: "Build" },
  { host: "builder", tab: "toolCatalog", label: "Tools", de: "Werkzeuge", group: "Reference" },
];

export function agentsAreaGroup(key: string): string {
  return AGENTS_AREA_ENTRIES.find((entry) => entry.host === "agents" && entry.key === key)?.group ?? "";
}
