// What the backend would refuse about an agent step (workflow_runs/graph.py _validate_phase), one check per concern.
import type { DefNode, DesignerCatalog, FieldIssue } from "../types";
import { list, record, text } from "./issueValues";
import { CAPABILITY_ORDER, capabilityName, toolName } from "./labels";

type Config = Record<string, unknown>;
type Agent = DesignerCatalog["agents"][number];

// Tools that write without the path decision (backend path_rules.PATH_UNCHECKED_TOOLS).
export const SHELL_TOOLS = ["bash", "run_cli_command", "run_validation_commands"];

function agentIssues(agentKey: string, agent: Agent | undefined): FieldIssue[] {
  if (!agentKey) return [{ path: "config.agent", message: "Choose the agent that does this step." }];
  if (!agent) return [{ path: "config.agent", message: "This agent no longer exists. Choose another one." }];
  return [];
}

function technicalNameIssues(config: Config, contract: Config): FieldIssue[] {
  return (["workflow_id", "workflow_class"] as const)
    .filter((key) => !text(contract[key]) && !text(config[key]))
    .map((key) => ({
      path: `config.workflow_contract.${key}`,
      message: "This step has no technical name yet. Change any setting of the step and it is set by itself.",
    }));
}

function capabilityIssues(contract: Config, agent: Agent | undefined): FieldIssue[] {
  const path = "config.workflow_contract.capability_class";
  const capability = text(contract.capability_class);
  if (!CAPABILITY_ORDER.includes(capability as (typeof CAPABILITY_ORDER)[number]))
    return [{ path, message: "Choose what this step may do." }];
  if (agent && CAPABILITY_ORDER.indexOf(capability as never) > CAPABILITY_ORDER.indexOf(agent.capability_ceiling))
    return [{ path, message: `${agent.name} may do at most: ${capabilityName(agent.capability_ceiling)}.` }];
  return [];
}

function completionIssues(contract: Config, catalog: DesignerCatalog): FieldIssue[] {
  const issues: FieldIssue[] = [];
  const steps = list(contract.source_steps);
  const checks = list(contract.checks);
  if (!steps.some((step) => text(record(step)?.tool)) && !checks.length)
    issues.push({ path: "config.workflow_contract.checks",
      message: "Add at least one “done when” check or required step, so the run knows when this step is done." });
  steps.forEach((step, index) => {
    if (!text(record(step)?.tool))
      issues.push({ path: `config.workflow_contract.source_steps.${index}.tool`, message: "Choose the tool of this step." });
  });
  checks.forEach((check, index) => {
    const type = text(record(check)?.type);
    if (!type) issues.push({ path: `config.workflow_contract.checks.${index}.type`, message: "Choose what is checked." });
    else if (!catalog.checkTypes.some((item) => item.type === type))
      issues.push({ path: `config.workflow_contract.checks.${index}.type`, message: "This kind of check is not known." });
  });
  return issues;
}

function resultValueIssues(results: unknown): FieldIssue[] {
  if (results === undefined) return [];
  const path = "config.result_values";
  const values = list(results).map(text);
  if (!Array.isArray(results) || values.some((value) => !value))
    return [{ path, message: "Each possible result needs a name." }];
  if (new Set(values).size !== values.length)
    return [{ path, message: "Each possible result may appear only once." }];
  if (values.includes("otherwise"))
    return [{ path, message: "“Otherwise” is taken by conditions; choose another name." }];
  return [];
}

function pathRuleIssues(config: Config, rules: unknown): FieldIssue[] {
  if (rules === undefined || rules === null) return [];
  const body = record(rules);
  if (!body || !Object.keys(body).length || Object.keys(body).some((key) => !["write", "create", "protect_confirmed_tests"].includes(key)))
    return [{ path: "config.workflow_contract.path_rules", message: "Where it may write: use the fields below." }];
  const issues: FieldIssue[] = [];
  for (const key of ["write", "create"] as const) {
    const patterns = body[key];
    if (patterns !== undefined && (!Array.isArray(patterns) || !patterns.length || !patterns.every((item) => text(item))))
      issues.push({ path: `config.workflow_contract.path_rules.${key}`, message: "List at least one path, one per line." });
  }
  if (body.create !== undefined && body.protect_confirmed_tests !== true)
    issues.push({ path: "config.workflow_contract.path_rules.create",
      message: "New files can only be allowed when the confirmed tests are protected." });
  const allowed = list(record(config.tool_policy)?.allowlist).map(text);
  const shells = SHELL_TOOLS.filter((tool) => allowed.includes(tool));
  if (shells.length)
    issues.push({ path: "config.tool_policy.allowlist",
      message: `With write limits the step cannot use ${shells.map(toolName).join(", ")}: a shell could write anywhere.` });
  return issues;
}

export function phaseIssues(node: DefNode, catalog: DesignerCatalog): FieldIssue[] {
  const config = node.config ?? {};
  const contract = record(config.workflow_contract);
  const agentKey = text(config.agent);
  const agent = catalog.agents.find((item) => item.key === agentKey);
  const issues = agentIssues(agentKey, agent);
  if (!contract)
    return [...issues, { path: "config.workflow_contract", message: "Say what this step may do and when it is done." }];
  return [
    ...issues,
    ...technicalNameIssues(config, contract),
    ...capabilityIssues(contract, agent),
    ...completionIssues(contract, catalog),
    ...resultValueIssues(config.result_values),
    ...pathRuleIssues(config, contract.path_rules),
  ];
}
