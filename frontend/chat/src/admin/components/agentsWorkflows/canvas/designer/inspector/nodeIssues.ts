// Instant feedback in the side panel: what the backend would refuse about one box (workflow_runs/graph.py
// _validate_node / _validate_phase / decider), said in plain words at the field it concerns. The backend stays the
// authority; the canvas core merges its messages with these.
import type { DefNode, DesignerCatalog, FieldIssue } from "../types";
import { resultValues } from "./exitValues";
import { list, record, text } from "./issueValues";
import { OPERATORS_BY_KIND, exitName } from "./labels";
import { ON_OPEN_HIGH_KEY, onOpenHighIssue } from "./onOpenHigh";
import { phaseIssues } from "./phaseIssues";

export { SHELL_TOOLS } from "./phaseIssues";

type Config = Record<string, unknown>;

const DECIDER_VALUES = ["requester", "item_owner", "handoff_owner", "spec_origin"];

function commonIssues(node: DefNode, config: Config, catalog: DesignerCatalog): FieldIssue[] {
  const issues: FieldIssue[] = [];
  if (!text(node.label)) issues.push({ path: "label", message: "Give this box a name." });
  const decider = config.decider;
  if (decider !== undefined && (typeof decider !== "string"
      || !(DECIDER_VALUES.includes(decider) || (decider.startsWith("role:") && catalog.deciders.includes(decider)))))
    issues.push({ path: "config.decider", message: "Choose who decides." });
  const openHigh = onOpenHighIssue(node.type, config);
  if (openHigh) issues.push({ path: `config.${ON_OPEN_HIGH_KEY}`, message: openHigh });
  return issues;
}

function gateIssues(config: Config, nodes: DefNode[], catalog: DesignerCatalog): FieldIssue[] {
  const issues: FieldIssue[] = [];
  const checks = list(config.checks);
  if (!checks.length) issues.push({ path: "config.checks", message: "Add at least one check." });
  checks.forEach((check, index) => {
    const type = text(record(check)?.type);
    if (!catalog.gateCheckTypes.includes(type))
      issues.push({ path: `config.checks.${index}.type`,
        message: type ? "A check box cannot judge this kind of check." : "Choose what is checked." });
  });
  const phase = text(config.phase);
  if (phase && !nodes.some((item) => item.id === phase && item.type === "phase"))
    issues.push({ path: "config.phase", message: "This agent step no longer exists." });
  return issues;
}

function fieldConditionIssues(config: Config, catalog: DesignerCatalog): FieldIssue[] {
  const issues: FieldIssue[] = [];
  const field = (catalog.workItemFields ?? []).find((item) => item.key === text(config.field));
  if (!field) {
    issues.push({ path: "config.field", message: text(config.field) ? "This field of the ticket is not known." : "Choose the field of the ticket." });
    return issues;
  }
  if (!(OPERATORS_BY_KIND[field.kind] ?? []).includes(text(config.operator)))
    issues.push({ path: "config.operator", message: "Choose how the field is compared." });
  const value = config.value;
  if (field.kind === "number") {
    if (typeof value !== "number" || !Number.isFinite(value)) issues.push({ path: "config.value", message: "Enter a number to compare with." });
  } else if (!text(value)) {
    issues.push({ path: "config.value", message: "Enter the value to compare with." });
  } else if (field.kind === "enum" && field.values?.length && !field.values.includes(text(value))) {
    issues.push({ path: "config.value", message: `${field.label} never has this value.` });
  }
  return issues;
}

function decisionIssues(config: Config, nodes: DefNode[], catalog: DesignerCatalog): FieldIssue[] {
  if (config.check === "field") return fieldConditionIssues(config, catalog);
  const source = nodes.find((item) => item.id === text(config.source));
  const allowed = source ? resultValues(source, catalog) : null;
  if (!source || !allowed?.length)
    return [{ path: "config.source", message: "Choose the box whose result this condition looks at." }];
  const issues: FieldIssue[] = [];
  const options = list(config.options).map(text).filter(Boolean);
  if (!options.length) issues.push({ path: "config.options", message: "Choose at least one result to branch on." });
  const unknown = options.filter((option) => !allowed.includes(option));
  if (unknown.length)
    issues.push({ path: "config.options",
      message: `${source.label || "That box"} never ends with: ${unknown.map(exitName).join(", ")}.` });
  return issues;
}

function platformActionIssues(config: Config, catalog: DesignerCatalog): FieldIssue[] {
  const issues: FieldIssue[] = [];
  const action = text(config.action);
  if (action) {
    if (!catalog.platformActions.some((item) => item.key === action))
      issues.push({ path: "config.action", message: "This platform action is not known." });
  } else if (!text(config.tool)) {
    issues.push({ path: "config.action", message: "Choose a platform action (or, under Technical details, a tool)." });
  }
  if ("arguments" in config && !record(config.arguments))
    issues.push({ path: "config.arguments", message: "The arguments must be a set of named values." });
  return issues;
}

function watchIssues(config: Config, catalog: DesignerCatalog): FieldIssue[] {
  const conditions = list(config.conditions).map(text).filter(Boolean);
  if (!conditions.length) return [{ path: "config.conditions", message: "Choose at least one event to wait for." }];
  if (conditions.some((item) => !catalog.watchConditions.includes(item)))
    return [{ path: "config.conditions", message: "One of these events is not known." }];
  return [];
}

function subWorkflowIssues(config: Config, catalog: DesignerCatalog): FieldIssue[] {
  const key = text(config.workflow_key);
  if (!key) return [{ path: "config.workflow_key", message: "Choose the workflow that runs here." }];
  if (!catalog.workflows.some((item) => item.key === key))
    return [{ path: "config.workflow_key", message: "This workflow is not published (any more)." }];
  return [];
}

function typeIssues(node: DefNode, config: Config, nodes: DefNode[], catalog: DesignerCatalog): FieldIssue[] {
  switch (node.type) {
    case "phase":
      return phaseIssues(node, catalog);
    case "gate":
      return gateIssues(config, nodes, catalog);
    case "decision":
      return decisionIssues(config, nodes, catalog);
    case "outcome":
      return catalog.outcomes.includes(text(config.outcome)) ? []
        : [{ path: "config.outcome", message: "Choose how the workflow ends here." }];
    case "platform_action":
      return platformActionIssues(config, catalog);
    case "user_confirmation":
      return catalog.confirmationSubjects.includes(text(config.subject)) ? []
        : [{ path: "config.subject", message: "Choose what the person confirms." }];
    case "user_conversation":
      return text(config.question) ? []
        : [{ path: "config.question", message: "Write the question the person is asked." }];
    case "watch":
      return watchIssues(config, catalog);
    case "sub_workflow":
      return subWorkflowIssues(config, catalog);
    default:
      return [];
  }
}

export function nodeConfigIssues(node: DefNode, nodes: DefNode[], catalog: DesignerCatalog): FieldIssue[] {
  const config = node.config ?? {};
  return [...commonIssues(node, config, catalog), ...typeIssues(node, config, nodes, catalog)];
}
