import { ruleFromDraft, type RuleDraft, type ToolRule } from "../../../features/workspaceSettings/workspaceSettingsModel";
import type { CodingRuleRow, RuleEditPlace } from "./codingRulesTable";

export const EDIT_PLACES: Record<RuleEditPlace, string> = {
  workspaceCoding: "Workspace settings › Coding tools & devices",
  cedarPolicies: "Settings › Policies",
  policies: "Tool & approval policies",
  approvalRule: "Approval rule",
  pipeline: "Delivery pipeline",
};

/** A built-in rule only: it applies to every Workspace and is not changed in a Workspace. */
export function builtInOnly(row: CodingRuleRow): boolean {
  return row.sources.includes("Built-in") && !row.sources.includes("Workspace");
}

/** The draft of a stored rule, for its edit form. */
export function draftOf(rule: ToolRule | null): RuleDraft {
  if (!rule) return { kind: "command_prefix_denied", command: "", argument: "", glob: "" };
  return {
    kind: rule.kind,
    command: (rule.kind === "command_prefix_denied" ? rule.prefix ?? [] : rule.command ?? []).join(" "),
    argument: rule.argument ?? "",
    glob: rule.glob ?? "",
  };
}

/** The rule as saved: a changed rule keeps its id, so its history and the server's references stay. */
export function savedRule(draft: RuleDraft, current: ToolRule | null, taken: string[]): ToolRule {
  const next = ruleFromDraft(draft, taken.filter((id) => id !== current?.id));
  if (!current) return next;
  // A path rule keeps the file tools it was set up with.
  const tools = current.kind === "path_denied" && next.kind === "path_denied" && current.tools?.length ? current.tools : next.tools;
  return { ...next, id: current.id, ...(tools ? { tools } : {}) };
}
