import { text, type Locale } from "../../i18n/index";
import type { StatusTone } from "../../layout/StatusLabel";
import type { ServerStatus } from "./mcpAllow/mcpAllowContract";
import type { MCPServer } from "./mcpTypes";

type ServerFacts = Pick<MCPServer, "connected" | "is_active" | "tool_count" | "catalog_slug" | "owner_scope">;

export function mcpServerState(server: ServerFacts, locale: Locale = "en"): { label: string; tone: StatusTone } {
  if (server.is_active === false) return { label: text(locale, "Inactive", "Inaktiv"), tone: "neutral" };
  return { label: server.connected ? text(locale, "Connected", "Verbunden") : text(locale, "Not connected", "Nicht verbunden"), tone: "neutral" };
}

export const mcpSourceLabel = (server: ServerFacts, locale: Locale = "en") =>
  (server.catalog_slug ? text(locale, "Catalog", "Katalog") : text(locale, "Custom", "Eigener Server"));

export const mcpScopeLabel = (server: ServerFacts, locale: Locale = "en") =>
  (server.owner_scope === "platform" ? text(locale, "Platform", "Plattform") : text(locale, "Workspace", "Arbeitsbereich"));

export const mcpToolsText = (server: ServerFacts) => (server.connected ? String(server.tool_count) : "—");

export function mcpAllowedLabel(status: ServerStatus | undefined, locale: Locale = "en"): { label: string; tone: StatusTone } | null {
  if (!status) return null;
  const count = status.allowedWorkspaces;
  if (!count) return { label: text(locale, "Not allowed", "Nicht erlaubt"), tone: "attention" };
  const noun = count === 1 ? text(locale, "Workspace", "Arbeitsbereich") : text(locale, "Workspaces", "Arbeitsbereiche");
  return { label: `${count} ${noun}`, tone: "neutral" };
}
