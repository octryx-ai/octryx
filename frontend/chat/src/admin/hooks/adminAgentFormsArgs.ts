// The arguments of the agent form controller: the agent state slice mapped onto the form's values and setters.
import type { UseAdminAgentFormsArgs } from "./useAdminAgentForms.types";
import type { useAdminAgentState } from "./useAdminAgentState";

type AdminAgentState = ReturnType<typeof useAdminAgentState>;

/** The fields of the agent itself. */
function agentFormFields(agentState: AdminAgentState) {
  return {
    agentFormName: agentState.agentFormName,
    setAgentFormName: agentState.setAgentFormName,
    agentFormDescription: agentState.agentFormDescription,
    setAgentFormDescription: agentState.setAgentFormDescription,
    agentFormGoal: agentState.agentFormGoal,
    setAgentFormGoal: agentState.setAgentFormGoal,
    agentFormType: agentState.agentFormType,
    setAgentFormType: agentState.setAgentFormType,
    agentFormThinking: agentState.agentFormThinking,
    setAgentFormThinking: agentState.setAgentFormThinking,
    agentFormRuntimeId: agentState.agentFormRuntimeId,
    setAgentFormRuntimeId: agentState.setAgentFormRuntimeId,
    agentFormGroupId: agentState.agentFormGroupId,
    setAgentFormGroupId: agentState.setAgentFormGroupId,
    agentFormBranchPrefix: agentState.agentFormBranchPrefix,
    setAgentFormBranchPrefix: agentState.setAgentFormBranchPrefix,
    agentFormRequireSelfReview: agentState.agentFormRequireSelfReview,
    setAgentFormRequireSelfReview: agentState.setAgentFormRequireSelfReview,
    agentFormToolSurface: agentState.agentFormToolSurface,
    setAgentFormToolSurface: agentState.setAgentFormToolSurface,
    agentFormReplyFormat: agentState.agentFormReplyFormat,
    setAgentFormReplyFormat: agentState.setAgentFormReplyFormat,
    agentFormSystemPrompt: agentState.agentFormSystemPrompt,
    setAgentFormSystemPrompt: agentState.setAgentFormSystemPrompt,
    agentFormOutputPrompt: agentState.agentFormOutputPrompt,
    setAgentFormOutputPrompt: agentState.setAgentFormOutputPrompt,
    agentFormSetup: agentState.agentFormSetup,
    setAgentFormSetup: agentState.setAgentFormSetup,
    agentFormPreferredSkillIds: agentState.agentFormPreferredSkillIds,
    setAgentFormPreferredSkillIds: agentState.setAgentFormPreferredSkillIds,
    agentFormBlockedSkillIds: agentState.agentFormBlockedSkillIds,
    setAgentFormBlockedSkillIds: agentState.setAgentFormBlockedSkillIds,
    agentFormActive: agentState.agentFormActive,
    setAgentFormActive: agentState.setAgentFormActive,
    setAgentFormLoading: agentState.setAgentFormLoading,
    setAgentFormError: agentState.setAgentFormError,
  };
}

/** The fields of one step of the agent. */
function agentStepFormFields(agentState: AdminAgentState) {
  return {
    agentStepFormFor: agentState.agentStepFormFor,
    setAgentStepFormFor: agentState.setAgentStepFormFor,
    editingAgentStep: agentState.editingAgentStep,
    setEditingAgentStep: agentState.setEditingAgentStep,
    agentStepFormName: agentState.agentStepFormName,
    setAgentStepFormName: agentState.setAgentStepFormName,
    agentStepFormType: agentState.agentStepFormType,
    setAgentStepFormType: agentState.setAgentStepFormType,
    agentStepFormInstructions: agentState.agentStepFormInstructions,
    setAgentStepFormInstructions: agentState.setAgentStepFormInstructions,
    agentStepFormSuccessCriteria: agentState.agentStepFormSuccessCriteria,
    setAgentStepFormSuccessCriteria: agentState.setAgentStepFormSuccessCriteria,
    agentStepFormAllowedTools: agentState.agentStepFormAllowedTools,
    setAgentStepFormAllowedTools: agentState.setAgentStepFormAllowedTools,
    agentStepFormConfig: agentState.agentStepFormConfig,
    setAgentStepFormConfig: agentState.setAgentStepFormConfig,
    agentStepFormEnabled: agentState.agentStepFormEnabled,
    setAgentStepFormEnabled: agentState.setAgentStepFormEnabled,
    setAgentStepFormLoading: agentState.setAgentStepFormLoading,
    setAgentStepFormError: agentState.setAgentStepFormError,
  };
}

export function adminAgentFormsArgs(
  readJson: UseAdminAgentFormsArgs["readJson"],
  agentModes: UseAdminAgentFormsArgs["agentModes"],
  agentState: AdminAgentState,
): UseAdminAgentFormsArgs {
  return {
    readJson,
    agentModes,
    panelAgents: agentState.panelAgents,
    setPanelAgents: agentState.setPanelAgents,
    selectedAgentPanelId: agentState.selectedAgentPanelId,
    setSelectedAgentPanelId: agentState.setSelectedAgentPanelId,
    agentBuilderMeta: agentState.agentBuilderMeta,
    setAgentBuilderMeta: agentState.setAgentBuilderMeta,
    setShowAgentForm: agentState.setShowAgentForm,
    editingAgent: agentState.editingAgent,
    setEditingAgent: agentState.setEditingAgent,
    ...agentFormFields(agentState),
    ...agentStepFormFields(agentState),
  };
}
