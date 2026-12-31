import { readJson } from "../features/api/chatApiClient";
import { useThreadSidebarActions } from "./useThreadSidebarActions";

export function useThreadUiActions({
  selectedSessionId,
  selectedProjectId,
  selectedRuntimeTargetId,
  canDeleteThreads,
  loadState,
  refreshThreadList,
  setSelectedAgentId,
  setSelectedAgentGroupId,
  setRoutingOverridesEnabled,
  beginComposerThreadSwitch,
  focusComposer,
}: {
  selectedSessionId: string | null;
  selectedProjectId: string;
  selectedRuntimeTargetId: string;
  canDeleteThreads: boolean;
  loadState: (
    search?: string,
    options?: { preserveTrace?: boolean; silent?: boolean },
  ) => Promise<void>;
  refreshThreadList?: () => void;
  setSelectedAgentId: (value: string) => void;
  setSelectedAgentGroupId: (value: string) => void;
  setRoutingOverridesEnabled: (enabled: boolean) => void;
  beginComposerThreadSwitch?: (targetSessionId: string) => void;
  focusComposer?: () => void;
}) {
  return useThreadSidebarActions({
    selectedSessionId,
    selectedProjectId,
    selectedRuntimeTargetId,
    canDeleteThreads,
    readJson,
    loadState,
    refreshThreadList,
    beginComposerThreadSwitch,
    focusComposer,
    prepareNewThread: () => {
      setSelectedAgentId("");
      setSelectedAgentGroupId("");
      setRoutingOverridesEnabled(false);
    },
  });
}
