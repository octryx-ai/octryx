import { useMemo } from "react";

import { useAdminNavigation } from "../../../features/navigation/adminNavigation";
import { AgentWorkspacePage } from "./AgentWorkspacePage";
import { agentReadiness, selectedListAgent, type AgentListAgent } from "./agentListModel";

type AgentListPanelProps = {
  ctx: Record<string, unknown>;
};

// The open agent's one canonical page (settings, steps, test, used by); "Edit settings" opens the settings
// drawer. ``?agent_id=`` opens an agent directly (links from workflows); useAgentLink keeps it and the page together.
export function AgentListPanel({ ctx }: AgentListPanelProps) {
  const {
    agentBuilderMeta,
    availableAgentModes,
    handleDeleteAgent,
    handleOpenAgentForm,
    onClose,
    panelAgents,
    projects,
    selectedAgentPanelId,
    setSelectedAgentPanelId,
  } = ctx as Record<string, any>;
  const { openAdminTab } = useAdminNavigation();
  const agents: AgentListAgent[] = useMemo(() => (Array.isArray(panelAgents) ? panelAgents : []), [panelAgents]);
  const modes = Array.isArray(agentBuilderMeta?.agent_modes)
    ? agentBuilderMeta.agent_modes
    : Array.isArray(availableAgentModes)
      ? availableAgentModes
      : [];
  const projectOptions = Array.isArray(agentBuilderMeta?.projects)
    ? agentBuilderMeta.projects
    : Array.isArray(projects)
      ? projects
      : [];
  const selected = selectedListAgent<AgentListAgent>(agents, selectedAgentPanelId);

  // The edit drawer opens over the agent page and returns to it after saving.
  const editAgent = (agent: AgentListAgent) => handleOpenAgentForm(agent);

  if (selected) {
    return (
      <AgentWorkspacePage
        agent={selected}
        ctx={ctx}
        readiness={agentReadiness(selected, modes, projectOptions)}
        workspaces={projectOptions}
        onBack={() => setSelectedAgentPanelId(null)}
        onEdit={() => editAgent(selected)}
        onDelete={() => void handleDeleteAgent(selected)}
        onLeave={onClose}
      />
    );
  }

  // The list itself is AgentsOverviewPage; this panel only shows the open agent's page.
  return null;
}
