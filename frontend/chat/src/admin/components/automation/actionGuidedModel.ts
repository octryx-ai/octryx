// The scheduler reads agent_definition_id, prompt and capability_class from config.
// Omitted capability runs read_only. The editor must never substitute a default for an unknown value.

import type { PermissionModeChoice } from "./permissionModeCatalog";
import type { PanelAgentRow } from "../taskTypes";

import type { ExecutionView, InstructionCheck } from "./actionGuidedExecution";
import type { GuidedConfigView } from "./actionGuidedConfig";

// ---- the submit gate --------------------------------------------------------------------------

export type GuidedSubmission = {
  canSubmit: boolean;
  blocker: string | null;
  /** Sent on create only; an existing Action's workspace is not changed. */
  projectId: string | null;
  agentType: string;
  /** Sent only when set (see actionDispatchBinding.ts); omitted keeps the stored binding. */
  dispatchBinding?: "agent_definition";
};

type AgentSelection = {
  workspaceId: string;
  agent: PanelAgentRow | null;
  agentAvailable: boolean;
  modeChoice: PermissionModeChoice;
};

type RunConfiguration = {
  config: GuidedConfigView;
  /** From `instructionCheck`, for a runnable execution only. */
  instruction?: InstructionCheck | null;
};

/** Why the chosen workspace, agent and run mode cannot be submitted, or null. */
function selectionBlocker(
  { workspaceId, agent, agentAvailable, modeChoice }: AgentSelection,
  agentType: string,
): string | null {
  if (!workspaceId) return "Choose the workspace this action runs in.";
  if (!agent) return "Choose the agent this action runs.";
  if (!agentAvailable) {
    return "The chosen agent is not active or not available in this workspace. Choose another agent.";
  }
  if (!agentType)
    return "This agent has no run mode. Set one on the agent's page first.";
  if (!modeChoice.canSubmit) {
    return modeChoice.state === "invalid_stored"
      ? `The agent's run mode "${agentType}" no longer exists, so the action cannot be saved. Change it on the agent's page.`
      : modeChoice.message || "Run modes are not available.";
  }
  return null;
}

/** Why the saved config or a missing instruction cannot be submitted, or null. */
function configurationBlocker({
  config,
  instruction,
}: RunConfiguration): string | null {
  if (config.error) return `${config.error} Fix it under Advanced.`;
  if (config.promptInvalid)
    return 'The saved instruction is not text. Fix "prompt" under Advanced.';
  if (config.capabilityInvalid) {
    return `The saved capability_class ${config.capabilityInvalid} is not one of read_only, change or deliver.`;
  }
  if (config.reserved.length) {
    return `Remove ${config.reserved.map((key) => `"${key}"`).join(" and ")} from Config (JSON).`;
  }
  if (!config.prompt.trim() && instruction?.state === "missing") {
    return instruction.source === "published"
      ? "The published revision of this agent has no instructions of its own (goal, prompts or steps), so its runs would be refused. Add an instruction for each run."
      : "This agent has no instructions of its own (goal, prompts or steps), so its runs would be refused. Add an instruction for each run.";
  }
  return null;
}

export function guidedSubmission({
  isNew,
  execution,
  ...input
}: AgentSelection &
  RunConfiguration & {
    isNew: boolean;
    execution: ExecutionView;
  }): GuidedSubmission {
  const agentType = input.agent?.agentType?.trim() || "";
  const blocker =
    selectionBlocker(input, agentType) ??
    (execution.runnable ? configurationBlocker(input) : execution.text);
  return {
    canSubmit: blocker === null,
    blocker,
    projectId: isNew ? input.workspaceId || null : null,
    agentType,
  };
}
