// Settings → Security → Tool & approval policies. Pure: reads
// `/api/v1/admin/tool-approvals` (backend services/tool_approval_policy.py) and words the rules.
import { text as t, type Locale } from "../../../i18n/index";
import { UNATTENDED_WARNING } from "../../../features/securityControls/securityControlsModel";

// `unattended_allowed_tools`: tools a run no person started may use to write without an approval; the platform
// default's alone (a Workspace never stores one).
export type ApprovalPolicy = {
  require_for_risks: string[]; require_for_tools: string[]; exempt_tools: string[]; unattended_allowed_tools: string[];
};
export type WorkspaceApproval = { id: string; name: string; mode: "inherit" | "add"; own: ApprovalPolicy; effective: Partial<ApprovalPolicy> };
export type ToolInfo = { name: string; risk: string };
export type McpOverview = { servers: string[]; workspaces: { id: string; name: string; servers: Record<string, boolean> }[] };
export type ToolApprovals = { defaults: ApprovalPolicy; risks: string[]; tools: ToolInfo[]; workspaces: WorkspaceApproval[]; mcp: McpOverview };

const isRecord = (value: unknown): value is Record<string, unknown> => typeof value === "object" && value !== null && !Array.isArray(value);
const strings = (value: unknown) => (Array.isArray(value) ? value.map((item) => String(item)) : []);
const text = (value: unknown) => (typeof value === "string" ? value : "");

export const EMPTY_POLICY: ApprovalPolicy = { require_for_risks: [], require_for_tools: [], exempt_tools: [], unattended_allowed_tools: [] };

export function readPolicy(value: unknown): ApprovalPolicy {
  const record = isRecord(value) ? value : {};
  return {
    require_for_risks: strings(record.require_for_risks), require_for_tools: strings(record.require_for_tools),
    exempt_tools: strings(record.exempt_tools), unattended_allowed_tools: strings(record.unattended_allowed_tools),
  };
}

export function readToolApprovals(payload: unknown): ToolApprovals | null {
  if (!isRecord(payload) || !isRecord(payload.default)) return null;
  const mcp = isRecord(payload.mcp) ? payload.mcp : {};
  return {
    defaults: readPolicy(payload.default),
    risks: strings(payload.risks),
    tools: Array.isArray(payload.tools) ? payload.tools.filter(isRecord).map((tool) => ({ name: text(tool.name), risk: text(tool.risk) })) : [],
    workspaces: Array.isArray(payload.workspaces) ? payload.workspaces.filter(isRecord).map((row) => ({
      id: text(row.id), name: text(row.name), mode: row.mode === "add" ? "add" : "inherit", own: readPolicy(row.own),
      effective: readPolicy(row.effective),
    })) : [],
    mcp: {
      servers: strings(mcp.servers),
      workspaces: Array.isArray(mcp.workspaces) ? mcp.workspaces.filter(isRecord).map((row) => ({
        id: text(row.id), name: text(row.name),
        servers: isRecord(row.servers) ? Object.fromEntries(Object.entries(row.servers).map(([key, value]) => [key, value === true])) : {},
      })) : [],
    },
  };
}

/** What applies in a Workspace: the platform default plus its own risks and tools; exemptions are the default's alone. */
export function effectiveApprovals(defaults: ApprovalPolicy, own: ApprovalPolicy | null): ApprovalPolicy {
  const union = (a: string[], b: string[] = []) => Array.from(new Set([...a, ...b]));
  return {
    ...defaults,
    require_for_risks: union(defaults.require_for_risks, own?.require_for_risks),
    require_for_tools: union(defaults.require_for_tools, own?.require_for_tools),
  };
}

/** The PUT body of a Workspace's approvals: never `unattended_allowed_tools` (the platform default's alone). */
export function workspaceApprovalBody(mode: "inherit" | "add", policy: ApprovalPolicy): Record<string, unknown> {
  if (mode === "inherit") return { mode };
  return { mode, require_for_risks: policy.require_for_risks, require_for_tools: policy.require_for_tools, exempt_tools: policy.exempt_tools };
}

/** A tool name in words: `create_source_issue` → "Create source issue"; MCP names keep their server. */
export function toolLabel(name: string): string {
  if (name.startsWith("mcp__")) return name.replace(/^mcp__/, "MCP ").replace(/__/g, " · ");
  const words = name.replace(/[_-]+/g, " ").trim();
  return words ? words.charAt(0).toUpperCase() + words.slice(1) : name;
}

export const RISK_LABEL: Record<string, string> = { read: "Read", write: "Write", admin: "Admin", unknown: "Unknown" };

const RISK_LABEL_DE: Record<string, string> = { read: "Lesen", write: "Schreiben", admin: "Admin", unknown: "Unbekannt" };

export const riskLabel = (risk: string, locale: Locale = "en") => t(locale, RISK_LABEL[risk] ?? risk, RISK_LABEL_DE[risk] ?? risk);

/** One risk as a rule names it: "Admin risk" / "Risiko Admin". */
export const riskRuleText = (risk: string, locale: Locale = "en") =>
  t(locale, `${riskLabel(risk, "en")} risk`, `Risiko ${riskLabel(risk, "de")}`);

export function policySummary(policy: ApprovalPolicy, locale: Locale = "en"): string {
  const parts: string[] = [];
  const tools = policy.require_for_tools.length;
  if (policy.require_for_risks.length) {
    const risks = policy.require_for_risks.map((risk) => riskLabel(risk, locale)).join(", ");
    parts.push(t(locale, `${risks} risk`, `Risiko ${risks}`));
  }
  if (tools) parts.push(t(locale, `${tools} ${tools === 1 ? "tool" : "tools"}`, `${tools} ${tools === 1 ? "Werkzeug" : "Werkzeuge"}`));
  return parts.length ? parts.join(", plus ") : t(locale, "Nothing", "Nichts");
}

export function workspaceSummary(row: WorkspaceApproval, locale: Locale = "en"): string {
  const platformDefault = t(locale, "Platform default", "Plattformstandard");
  if (row.mode === "inherit") return platformDefault;
  const added = [...row.own.require_for_tools.map(toolLabel), ...row.own.require_for_risks.map((risk) => riskRuleText(risk, locale))];
  return added.length ? `${t(locale, "Default", "Standard")} + ${added.join(", ")}` : platformDefault;
}

/** Whether a policy makes any tool call ask because of its risk or its name. */
export const asksForSomething = (policy: ApprovalPolicy) => policy.require_for_risks.length + policy.require_for_tools.length > 0;

export const unattendedWarning = (locale: Locale = "en") => t(locale, UNATTENDED_WARNING,
  "Hier aufgeführte Werkzeuge dürfen in Läufen, die keine Person gestartet hat, ohne Freigabe pro Aufruf schreiben.");

/** What an empty list of the platform default means (backend services/tool_approval/rules.py). */
export function emptyRuleText(key: keyof ApprovalPolicy, locale: Locale = "en"): string {
  switch (key) {
    case "require_for_risks": return t(locale, "None: no risk level asks a person.", "Keine: Keine Risikostufe fragt eine Person.");
    case "require_for_tools": return t(locale, "None: no tool is set to always ask.", "Keine: Kein Werkzeug fragt immer.");
    case "exempt_tools": return t(locale, "None: no tool is exempt from these rules.", "Keine: Kein Werkzeug ist von diesen Regeln ausgenommen.");
    default: return t(locale, "None: every external write of an unattended run waits for approval.",
      "Keine: Jeder externe Schreibvorgang eines unbeaufsichtigten Laufs wartet auf Freigabe.");
  }
}
