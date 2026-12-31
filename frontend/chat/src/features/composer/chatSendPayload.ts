// No mode field: the workflow's capability class and the platform decide.

import { executionTargetSendFields, type ExecutionTarget } from "../devices/executionTarget";

// The backend validates workflow_decisions against its closed catalog and never reads the prompt text.
export type MessageSendOptions = {
  workflowDecisions?: Record<string, string>;
  workflowKey?: string;
};

export type ChatSendSelection = {
  sessionId: string;
  projectId: string;
  runtimeTargetId: string;
  thinkingLevel: string;
  routingOverridesEnabled: boolean;
  agentId: string;
  workflowKey: string;
  executionTarget?: ExecutionTarget;
};

export function workflowDecisionsBody(options?: MessageSendOptions): {
  workflow_decisions?: Record<string, string>;
} {
  const decisions = options?.workflowDecisions;
  return decisions && Object.keys(decisions).length > 0
    ? { workflow_decisions: decisions }
    : {};
}

export function buildChatSendBody(
  prompt: string,
  selection: ChatSendSelection,
  options?: MessageSendOptions,
  // One key per draft message: a repeated send answers its thread instead of opening another.
  idempotencyKey?: string,
) {
  return {
    prompt,
    session_id: selection.sessionId,
    project_id: selection.projectId,
    runtime_target_id: selection.runtimeTargetId,
    workflow_key: options?.workflowKey || selection.workflowKey,
    thinking_level: selection.thinkingLevel,
    agent_id: selection.routingOverridesEnabled ? selection.agentId : "",
    ...workflowDecisionsBody(options),
    ...executionTargetSendFields(selection.executionTarget),
    ...(idempotencyKey ? { idempotency_key: idempotencyKey } : {}),
  };
}
