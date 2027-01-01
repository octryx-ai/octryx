import { text, type Locale } from "../../../i18n/index";
import {
  checkDetail, checkName, type DeniedRule, type EffectiveRules, type PolicyDenial, type ToolRuleDenial,
} from "./codingRulesApi";
import { rulesText } from "./codingRulesGerman";

export type RuleEditPlace = "workspaceCoding" | "cedarPolicies" | "policies" | "approvalRule" | "pipeline";

export type RulePart = string | { code: string };

export type CodingRuleRow = {
  key: string;
  what: string;
  rule: RulePart[];
  pattern?: string;
  appliesTo: string;
  sources: string[];
  edit: RuleEditPlace;
  ruleIds?: string[];
  tone: "block" | "approval" | "check" | "neutral";
};

export function ruleText(parts: RulePart[]): string {
  return parts.map((part) => (typeof part === "string" ? part : part.code)).join(" ");
}

const ACTION_WORDS: Record<string, string> = { run_command: "Commands", write_path: "Changing files", read_path: "Reading files" };
const FILE_EDIT_TOOLS = new Set(["Edit", "Write", "MultiEdit", "NotebookEdit"]);

export function fileToolsText(tools: string[], locale: Locale = "en"): string {
  const reads = tools.includes("Read");
  const edits = tools.some((tool) => FILE_EDIT_TOOLS.has(tool));
  if (reads && edits) return rulesText(locale, "Reading and changing files");
  if (edits) return rulesText(locale, "Changing files");
  if (reads) return rulesText(locale, "Reading files");
  return tools.join(", ") || rulesText(locale, "Files");
}

export function globText(glob: string, locale: Locale = "en"): string {
  const pattern = glob.trim();
  let match = /^\*\*\/([^*/?[\]]+)\/\*\*$/.exec(pattern);
  if (match) {
    const article = /^[aeiou.]/i.test(match[1]) ? "an" : "a";
    return text(locale, `Anything in ${article} ${match[1]} folder`, `Alles in einem Ordner ${match[1]}`);
  }
  match = /^(~?\/?[^*?[\]]+)\/\*\*$/.exec(pattern);
  if (match) return text(locale, `Anything in ${match[1]}`, `Alles in ${match[1]}`);
  match = /^\*\*\/\*(\.[^*/?[\]]+)$/.exec(pattern) ?? /^\*\*\/([^*/?[\]]+)$/.exec(pattern);
  if (match) return text(locale, `Any ${match[1]} file`, `Jede ${match[1]}-Datei`);
  match = /^\*\*\/([^/?[\]]+)$/.exec(pattern);
  if (match) return text(locale, `Any file named ${match[1]}`, `Jede Datei namens ${match[1]}`);
  return pattern;
}

function toolRuleRow(rule: ToolRuleDenial, locale: Locale): CodingRuleRow {
  const { command, argument } = rule;
  const commands = rulesText(locale, "Commands");
  const sources = [rule.origin === "workspace" ? "Workspace" : "Built-in"];
  if (typeof rule.published_version === "number") sources.push(`Policy v${rule.published_version}`);
  const base = { key: `tool:${rule.id}`, sources, edit: "workspaceCoding" as const, tone: "block" as const,
    ruleIds: rule.origin === "baseline" ? [] : rule.ids };
  if (rule.kind === "path_denied") {
    const glob = rule.glob;
    const words = globText(glob, locale);
    return { ...base, what: rulesText(locale, "Path blocked"), rule: words === glob ? [{ code: glob }] : [words],
      pattern: words === glob ? undefined : glob, appliesTo: fileToolsText(rule.tools, locale) };
  }
  if (rule.kind === "command_argument_denied") {
    return { ...base, what: rulesText(locale, "Argument blocked"),
      rule: [{ code: command }, rulesText(locale, "with"), { code: argument }], appliesTo: commands };
  }
  if (rule.kind === "command_requires_argument") {
    return { ...base, what: rulesText(locale, "Argument required"),
      rule: [{ code: command }, rulesText(locale, "only with"), { code: argument }], appliesTo: commands };
  }
  return { ...base, what: rulesText(locale, "Command blocked"), rule: [{ code: command }], appliesTo: commands };
}

function policyRow(rule: PolicyDenial, locale: Locale): CodingRuleRow {
  const commands = rule.actions.includes("run_command");
  const files = rule.actions.some((action) => action !== "run_command");
  return {
    key: `policy:${rule.id}`,
    what: rulesText(locale, commands && files ? "Action blocked" : commands ? "Command blocked" : "Path blocked"),
    rule: [rule.title],
    appliesTo: rule.actions.map((action) => rulesText(locale, ACTION_WORDS[action] ?? action)).join(", "),
    sources: [typeof rule.version === "number" ? `Policy v${rule.version}` : "Policy"],
    edit: "cedarPolicies",
    tone: "block",
  };
}

function deniedRow(rule: DeniedRule, locale: Locale): CodingRuleRow {
  return rule.source === "tool_rule" ? toolRuleRow(rule, locale) : policyRow(rule, locale);
}

export function collapseRows(rows: CodingRuleRow[]): CodingRuleRow[] {
  const byText = new Map<string, CodingRuleRow>();
  for (const row of rows) {
    const key = [row.what, ruleText(row.rule), row.pattern ?? "", row.appliesTo].join("\u0000").toLowerCase();
    const same = byText.get(key);
    if (!same) byText.set(key, { ...row, sources: [...row.sources], ruleIds: row.ruleIds ? [...row.ruleIds] : undefined });
    else {
      for (const source of row.sources) if (!same.sources.includes(source)) same.sources.push(source);
      for (const id of row.ruleIds ?? []) {
        same.ruleIds = same.ruleIds ?? [];
        if (!same.ruleIds.includes(id)) same.ruleIds.push(id);
      }
    }
  }
  // Array.from, not a spread: the unit-test loaders transpile to ES5, where a spread drops a Map iterator.
  return Array.from(byText.values());
}

const CHECK_EFFECTS: Record<string, string> = { warn: "warns", review: "asks for a review", block: "blocks" };

/** The table's rows in the shown language. `sources` stay the fixed English names (sourceName translates them). */
export function codingRuleRows(rules: EffectiveRules, locale: Locale = "en"): CodingRuleRow[] {
  const denied = collapseRows(rules.denied.map((rule) => deniedRow(rule, locale)));
  const approvals: CodingRuleRow[] = rules.needs_approval.items.map((entry) => ({
    key: `approval:${entry.kind}:${entry.value}`,
    what: rulesText(locale, "Needs approval"),
    rule: entry.kind === "risk"
      ? [text(locale, `Every tool of risk "${entry.value}"`, `Jedes Tool mit Risiko „${entry.value}“`)] : [{ code: entry.value }],
    appliesTo: rulesText(locale, "Tool calls"),
    sources: ["Tool & approval policies"],
    edit: "policies",
    tone: "approval",
  }));
  const fourEyes = rules.who_approves.rule !== "single_admin";
  const approver: CodingRuleRow = {
    key: "approver",
    what: rulesText(locale, "Who approves"),
    rule: [rulesText(locale, fourEyes ? "Four eyes: nobody approves their own request"
      : "Single admin: an admin may approve their own request")],
    appliesTo: rulesText(locale, "Plans, CI actions, policy changes"),
    sources: ["Approval rule"],
    edit: "approvalRule",
    tone: "neutral",
  };
  const checks: CodingRuleRow[] = rules.checks.items.map((check, index) => ({
    key: `check:${check.pipeline ?? ""}:${check.key ?? index}`,
    what: rulesText(locale, "Check"),
    rule: [`${checkName(check, locale)}: ${checkDetail(check, locale)}`],
    appliesTo: rulesText(locale, `Every change, ${CHECK_EFFECTS[check.effect] ?? check.effect}`),
    sources: [check.pipeline ? `Delivery pipeline (${check.pipeline})` : "Delivery pipeline"],
    edit: "pipeline",
    tone: "check",
  }));
  return [...denied, ...collapseRows(approvals), approver, ...checks];
}
