// The chat's Workspace choice: a change resets the agent picks and, on a new chat, reloads it for the Workspace.

import { buildChatSearch } from "../features/shell/appHelpers";
import { useChatWorkspaceSync } from "../features/workspace/useActiveWorkspace";
import type { LoadOptions } from "./chatBootstrapTypes";
import { openChatId } from "./sendOwnership";

type WorkspaceRef = Parameters<typeof useChatWorkspaceSync>[3][number];
type LoadState = (search: string, options?: LoadOptions) => Promise<unknown>;

/** What a Workspace choice changes. */
type WorkspaceChoiceTarget = {
  setSelectedProjectId: (projectId: string) => void;
  setSelectedAgentGroupId: (id: string) => void;
  setSelectedAgentId: (id: string) => void;
  setRoutingOverridesEnabled: (enabled: boolean) => void;
  selectedRuntimeTargetId: string;
  loadState: LoadState;
};

function workspaceChoiceHandlers({
  setSelectedProjectId,
  setSelectedAgentGroupId,
  setSelectedAgentId,
  setRoutingOverridesEnabled,
  selectedRuntimeTargetId,
  loadState,
}: WorkspaceChoiceTarget, hasSelectedSession: boolean) {
  const newChatSearch = (projectId: string) =>
    buildChatSearch({ newThread: true, projectId, runtimeTargetId: selectedRuntimeTargetId });

  // A workspace chosen in another area carries over to a new, unstarted chat.
  const carryOver = (projectId: string) => {
    setSelectedProjectId(projectId);
    setSelectedAgentGroupId("");
    setSelectedAgentId("");
  };

  const choose = (projectId: string) => {
    carryOver(projectId);
    setRoutingOverridesEnabled(false);
    if (!hasSelectedSession) {
      void loadState(newChatSearch(projectId));
    }
  };

  // Another Workspace chosen while an existing chat of a different one is on screen: a new chat there. For Global
  // ("", administrators) the new chat stays without a Workspace even where the bootstrap starts in the default one.
  const leaveSession = (projectId: string) => {
    const search = newChatSearch(projectId);
    window.history.pushState({}, "", `/chat${search}`);
    void loadState(search, projectId ? undefined : { onApplied: () => setSelectedProjectId("") });
  };

  return { choose, carryOver, leaveSession };
}

export function useChatProjectSelection({
  userId,
  projects,
  selectedProjectId,
  selectedSessionId,
  sessionProjectId,
  allowGlobalProjectSelection,
  chatVisible,
  ...target
}: WorkspaceChoiceTarget & {
  userId: string | null | undefined;
  projects: WorkspaceRef[];
  selectedProjectId: string;
  selectedSessionId: string | null;
  sessionProjectId?: string | null;
  allowGlobalProjectSelection: boolean;
  chatVisible: boolean;
}) {
  const hasSelectedSession = Boolean(selectedSessionId);
  const { choose, carryOver, leaveSession } = workspaceChoiceHandlers(target, hasSelectedSession);

  useChatWorkspaceSync(userId, selectedProjectId, carryOver, projects, hasSelectedSession,
    allowGlobalProjectSelection, chatVisible, leaveSession, !hasSelectedSession || (
      // The session and the composer selection can arrive in separate renders.
      chatVisible && openChatId(selectedSessionId) === selectedSessionId &&
      (!sessionProjectId || sessionProjectId === selectedProjectId)
    ));

  return choose;
}
