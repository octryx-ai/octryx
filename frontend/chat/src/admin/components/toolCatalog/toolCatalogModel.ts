import type { ToolSourceFilter, ToolPolicyFilter } from "./toolFilters";
export type { ToolSourceFilter, ToolPolicyFilter } from "./toolFilters";
// Pure presenter of the Tools page: source and availability labels, filters and search.
import type { AdminToolCatalogEntry } from "../../../features/governance/adminPanelTypes.usersProviders";
import type { Locale } from "../../../i18n/index";
import { toolCatalogWords } from "./toolCatalogText";

export type ToolSource = "base" | "connector" | "mcp" | "database";

// The filters in the order they are offered; toolCatalogText names them.
export const SOURCE_FILTERS: ToolSourceFilter[] = ["all", "core", "discoverable", "connector", "mcp", "database"];
export const POLICY_FILTERS: ToolPolicyFilter[] = ["all", "core", "discoverable", "change_only", "plan_excluded"];

export function inferToolSource(tool: Pick<AdminToolCatalogEntry, "name">): ToolSource {
  if (tool.name.startsWith("connector_")) return "connector";
  if (tool.name.startsWith("mcp__")) return "mcp";
  if (tool.name.startsWith("database_tool_")) return "database";
  return "base";
}

function namedConnector(value: unknown): string {
  return typeof value === "string" && value.trim() && value !== "system" ? value.trim() : "";
}

// Where a tool comes from: its connector(s), otherwise "Built-in".
export function toolSourceLabel(tool: AdminToolCatalogEntry, locale: Locale = "en"): string {
  if (inferToolSource(tool) === "connector") {
    const connectors = (Array.isArray(tool.connectors) ? tool.connectors : []).map(namedConnector).filter(Boolean);
    if (connectors.length) return connectors.join(", ");
  }
  return namedConnector(tool.default_connector) || toolCatalogWords(locale).builtin;
}

export function toolAvailability(
  tool: AdminToolCatalogEntry, locale: Locale = "en",
): { label: string; tone: "core" | "change" | "plan" | "discoverable" } {
  const words = toolCatalogWords(locale);
  const labels = [tool.is_core ? words.core : words.discoverable];
  if (tool.change_only) labels.push(words.changeOnly);
  if (tool.plan_excluded) labels.push(words.planExcluded);
  if (tool.plan_only) labels.push(words.planOnly);
  const tone = tool.is_core ? "core" : tool.change_only ? "change" : tool.plan_only || tool.plan_excluded ? "plan" : "discoverable";
  return { label: labels.join(" · "), tone };
}

/** Core tools (at hand in every turn) before those an agent has to find first. */
export function coreFirst<Tool extends Pick<AdminToolCatalogEntry, "is_core">>(tools: Tool[]): Tool[] {
  return [...tools.filter((tool) => tool.is_core), ...tools.filter((tool) => !tool.is_core)];
}

export function filterTools(
  tools: AdminToolCatalogEntry[],
  source: ToolSourceFilter,
  policy: ToolPolicyFilter,
): AdminToolCatalogEntry[] {
  return tools
    .filter((tool) => {
      if (source === "core") return tool.is_core;
      if (source === "discoverable") return !tool.is_core;
      if (source === "connector" || source === "mcp" || source === "database") return inferToolSource(tool) === source;
      return true;
    })
    .filter((tool) => {
      if (policy === "core") return tool.is_core;
      if (policy === "discoverable") return !tool.is_core;
      if (policy === "change_only") return tool.change_only;
      if (policy === "plan_excluded") return tool.plan_excluded;
      return true;
    });
}
