import type { AdminConnector } from "../../features/governance/adminPanelTypes.usersProviders";
import type { UseAdminConnectorManagementArgs } from "./useAdminConnectorManagement.types";
import { buildConnectorSaveBody } from "./connectorSaveBody";
import { connectorDraftActions } from "./connectorDraftActions";
import { providerModels } from "../providers/installedModels";
import type { RepositoryActions } from "../providers/types";
import { withSecretRebindConfirmation } from "../../features/navigation/secretRebind/secretRebindModel";
import {
  deleteConnector,
  expandConnector,
  saveConnector,
  setConnectorActive,
  testConnector,
  type ConnectorSaveOutcome,
} from "./connectorCoreRequests";

// Without a pack that manages repositories, nothing renders these actions and expanding a card loads none.
const NO_REPOSITORY_ACTIONS: RepositoryActions = {
  handleLoadGithubConnectorRepositories: async () => {},
  handleCreateGithubConnectorRepository: async () => {},
};

export function useAdminConnectorCoreActions(args: UseAdminConnectorManagementArgs) {
  const {
    getConnectorDraft,
    getConnectorPolicyDraft,
    setConnectorField,
    setConnectorPolicyField,
    addConnectorExtraTool,
    removeConnectorExtraTool,
    toggleConnectorDisabledTool,
  } = connectorDraftActions(args);
  const { handleLoadGithubConnectorRepositories, handleCreateGithubConnectorRepository } =
    providerModels.find((model) => model.repositoryActions)?.repositoryActions?.(args) ?? NO_REPOSITORY_ACTIONS;

  const handleExpandConnector = (toolName: string, connector: AdminConnector) =>
    expandConnector(args, toolName, connector, handleLoadGithubConnectorRepositories);

  // `confirmedBody`: the refused body, resent unchanged with confirm_secret_rebind=true (the explicit confirm step).
  const handleSaveConnector = (
    toolName: string,
    connector: AdminConnector,
    confirmedBody?: Record<string, unknown>,
  ): Promise<ConnectorSaveOutcome> =>
    saveConnector(args, toolName, connector, () =>
      confirmedBody
        ? withSecretRebindConfirmation(confirmedBody)
        : buildConnectorSaveBody(connector, getConnectorDraft(toolName), getConnectorPolicyDraft(toolName)));

  const handleTestConnector = (toolName: string) => testConnector(args, toolName);
  const handleDeleteConnector = (toolName: string, confirmName: string) =>
    deleteConnector(args, toolName, confirmName);
  const handleSetConnectorActive = (toolName: string, isActive: boolean) =>
    setConnectorActive(args, toolName, isActive);

  return {
    addConnectorExtraTool,
    getConnectorDraft,
    getConnectorPolicyDraft,
    handleCreateGithubConnectorRepository,
    handleDeleteConnector,
    handleExpandConnector,
    handleSetConnectorActive,
    handleLoadGithubConnectorRepositories,
    handleSaveConnector,
    handleTestConnector,
    removeConnectorExtraTool,
    setConnectorField,
    setConnectorPolicyField,
    toggleConnectorDisabledTool,
  };
}
