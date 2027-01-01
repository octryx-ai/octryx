import { AppContainerView } from "./chat/AppContainerView";
import { useAppContainerEffects } from "./chat/useAppContainerEffects";
import { useAppContainerState } from "./chat/useAppContainerState";
import { useAppContainerActions } from "./chat/useAppContainerActions";
import { useAppContainerData } from "./chat/useAppContainerData";
import { useWorkflowSelection } from "./chat/useWorkflowSelection";
import { useAppContainerViewProps } from "./chat/useAppContainerViewProps";
import { appContainerViewArgs } from "./chat/appContainerViewArgs";
import { whenMayLeave } from "./features/navigation/leaveGuard";
import { useNewChatWorkspaceId } from "./features/workspace/useActiveWorkspace";
import { appAreaNavigation } from "./chat/appAreaNavigation";
import { useChatReturn } from "./chat/chatReturn";
import { useSidebarThreads } from "./chat/useSidebarThreads";
import { useChatProjectSelection } from "./chat/useChatProjectSelection";
import { appContainerActionArgs, appContainerDataArgs, projectSelectionArgs } from "./chat/appContainerHookArgs";

const CHAT_THEME_STORAGE_KEY = "octryx-chat-theme";

// ── Admin Panel ───────────────────────────────────────────────────────────────

export function AppContainer() {
  const state = useAppContainerState({ chatThemeStorageKey: CHAT_THEME_STORAGE_KEY });
  const data = useAppContainerData(appContainerDataArgs(state));
  const workflowSelection = useWorkflowSelection({
    selectedSession: data.selectedSession,
    workspaceId: state.selectedProjectId,
  });
  // "New chat" starts in the active Workspace, never in the archived one the chat on screen may live in.
  const newChatProjectId = useNewChatWorkspaceId(state.chatState?.currentUser?.id, state.chatState?.projects ?? [],
    state.selectedProjectId, data.allowGlobalProjectSelection);
  const actions = useAppContainerActions(appContainerActionArgs({ state, data, workflowSelection, newChatProjectId }));
  const { sidebarThreadGroups, threadBulk, handleLoadThreadGroupPage } = useSidebarThreads({
    setChatState: state.setChatState,
    threadSearchQuery: state.threadSearchQuery,
    filteredThreadGroups: data.filteredThreadGroups,
    loadState: data.loadState,
    canDeleteThreads: data.canDeleteThreads,
    selectedSessionId: data.selectedSession?.id ?? null,
    newChatProjectId,
    selectedRuntimeTargetId: state.selectedRuntimeTargetId,
  });

  useAppContainerEffects({
    selectedSessionId: data.selectedSession?.id ?? null,
    chatTheme: state.chatTheme,
    chatThemeStorageKey: CHAT_THEME_STORAGE_KEY,
    setStatsOpen: state.setStatsOpen,
  });

  const handleProjectSelectionChange = useChatProjectSelection(projectSelectionArgs(state, data));

  // After the Workspace sync above, so it sees the Workspace the shown chat has just made the active one.
  const { chatReturn, keepChoice, loadNewChat } = useChatReturn({
    chatVisible: state.activeArea === "chat",
    session: data.selectedSession,
    projects: state.chatState?.projects ?? [],
    allowGlobal: data.allowGlobalProjectSelection,
    runtimeTargetId: state.selectedRuntimeTargetId,
    loadState: data.loadState,
    setSelectedProjectId: state.setSelectedProjectId,
  });
  const { openAreaPage, openChatAddress, openSettingsTab } = appAreaNavigation({
    activeArea: state.activeArea,
    setNavigation: state.setNavigation,
    setProfileDropdownOpen: state.setProfileDropdownOpen,
    setSidebarOpen: state.setSidebarOpen,
    chatReturn,
    keepChoice,
    loadNewChat,
  });
  const openChatSession = (id: string) => whenMayLeave(() => void actions.handleThreadSelect({ id }, openChatAddress));

  const viewProps = useAppContainerViewProps(appContainerViewArgs({
    state, data, workflowSelection, actions,
    shell: { openAreaPage, openChatSession, openSettingsTab, sidebarThreadGroups, threadBulk, handleLoadThreadGroupPage,
      handleProjectSelectionChange },
  }));

  return <AppContainerView {...viewProps} />;
}
