import { useRef, useState } from "react";

import type { ChatState } from "../types";
import type { ToolArtifact } from "../chatThreadTypes";
import { useComposerHistory } from "./useComposerHistory";
import { useAreaNavigationState } from "./useAreaNavigationState";
import { composerDraftScope } from "./composerDraftOwnership";
import { useScopedComposerDraft } from "./scopedComposerDraft";
import { useScopedSendState } from "./scopedSendState";

type ChatTheme = "dark" | "light";
const CHAT_SIDEBAR_COLLAPSED_STORAGE_KEY =
  "octryx.chat.sidebarCollapsed";

function readChatSidebarCollapsedPreference(): boolean {
  try {
    return (
      window.localStorage.getItem(CHAT_SIDEBAR_COLLAPSED_STORAGE_KEY) === "true"
    );
  } catch {
    return false;
  }
}

function storeChatSidebarCollapsedPreference(collapsed: boolean) {
  try {
    window.localStorage.setItem(
      CHAT_SIDEBAR_COLLAPSED_STORAGE_KEY,
      String(collapsed),
    );
  } catch {
    // Collapsing still works for the current render when storage is unavailable.
  }
}

// The chat, its theme and the routing choices of the composer, and the open/closed state of header panels.
function useChatRoutingState(chatThemeStorageKey: string) {
  const [chatState, setChatState] = useState<ChatState | null>(null);
  const [composerValue, setComposerValue] = useState("");
  const [chatTheme, setChatTheme] = useState<ChatTheme>(() => {
    const stored = window.localStorage.getItem(chatThemeStorageKey);
    return stored === "light" ? "light" : "dark";
  });
  const [selectedProjectId, setSelectedProjectId] = useState("");
  const [selectedRuntimeTargetId, setSelectedRuntimeTargetId] = useState("");
  const [selectedThinkingLevel, setSelectedThinkingLevel] = useState("light");
  const [selectedAgentGroupId, setSelectedAgentGroupId] = useState("");
  const [selectedAgentId, setSelectedAgentId] = useState("");
  const [routingOverridesEnabled, setRoutingOverridesEnabled] = useState(false);
  const [selectedModeKey, setSelectedModeKey] = useState("diagnosis");
  const [profileDropdownOpen, setProfileDropdownOpen] = useState(false);
  const [ttsEnabled, setTtsEnabled] = useState(false);
  const [traceOpen, setTraceOpen] = useState(false);
  const [statsOpen, setStatsOpen] = useState(false);
  const [taskErrorOpen, setTaskErrorOpen] = useState(false);
  const [workspacePanelOpen, setWorkspacePanelOpen] = useState(false);
  return {
    chatState, setChatState, composerValue, setComposerValue, chatTheme,
    setChatTheme, selectedProjectId, setSelectedProjectId, selectedRuntimeTargetId, setSelectedRuntimeTargetId,
    selectedThinkingLevel, setSelectedThinkingLevel, selectedAgentGroupId,
    setSelectedAgentGroupId, selectedAgentId, setSelectedAgentId, routingOverridesEnabled,
    setRoutingOverridesEnabled, selectedModeKey, setSelectedModeKey, profileDropdownOpen, setProfileDropdownOpen,
    ttsEnabled, setTtsEnabled, traceOpen, setTraceOpen, statsOpen, setStatsOpen, taskErrorOpen, setTaskErrorOpen,
    workspacePanelOpen, setWorkspacePanelOpen,
  };
}

// The shell: sidebar, area, admin start tab, rename dialog, thread search and the load state.
function useChatShellState() {
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [chatSidebarCollapsed, setChatSidebarCollapsedState] = useState(
    readChatSidebarCollapsedPreference,
  );
  const { navigation, setNavigation } = useAreaNavigationState();
  const [renameOpen, setRenameOpen] = useState(false);
  const [renameValue, setRenameValue] = useState("");
  const [threadSearchQuery, setThreadSearchQuery] = useState("");
  const [loading, setLoading] = useState(true);
  const setChatSidebarCollapsed = (
    value: boolean | ((current: boolean) => boolean),
  ) => {
    setChatSidebarCollapsedState((current) => {
      const next = typeof value === "function" ? value(current) : value;
      storeChatSidebarCollapsedPreference(next);
      return next;
    });
  };

  return {
    sidebarOpen, setSidebarOpen, chatSidebarCollapsed, setChatSidebarCollapsed, activeArea: navigation.area,
    adminPanelInitialTab: navigation.tab, pageVisit: navigation.visit, setNavigation, renameOpen, setRenameOpen, renameValue, setRenameValue,
    threadSearchQuery, setThreadSearchQuery, loading, setLoading,
  };
}

// The composer: mentions, slash commands, attachments, preview and the message history.
function useComposerState(userId: string | undefined) {
  const [atMention, setAtMention] = useState<{
    open: boolean;
    query: string;
    startPos: number;
  }>({
    open: false,
    query: "",
    startPos: -1,
  });
  const [slashCommand, setSlashCommand] = useState<{
    open: boolean;
    query: string;
  }>({ open: false, query: "" });
  const textareaRef = useRef<HTMLTextAreaElement | null>(null);
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const [uploadingAttachments, setUploadingAttachments] = useState(false);
  const [composerDragActive, setComposerDragActive] = useState(false);
  const [previewArtifact, setPreviewArtifact] = useState<ToolArtifact | null>(
    null,
  );
  const { chatHistoryStorageKey, composerHistory, setComposerHistory } = useComposerHistory(userId);
  const [composerHistoryIndex, setComposerHistoryIndex] = useState(-1);
  const composerNavigationDraftRef = useRef("");
  return {
    atMention, setAtMention, slashCommand, setSlashCommand, textareaRef,
    fileInputRef, uploadingAttachments, setUploadingAttachments,
    composerDragActive, setComposerDragActive, previewArtifact, setPreviewArtifact, composerHistory,
    setComposerHistory, composerHistoryIndex, setComposerHistoryIndex, composerNavigationDraftRef,
    chatHistoryStorageKey,
  };
}

export function useAppContainerState({ chatThemeStorageKey }: { chatThemeStorageKey: string }) {
  const routing = useChatRoutingState(chatThemeStorageKey);
  const scope = composerDraftScope(routing.chatState?.selectedSession?.id, routing.selectedProjectId);
  return {
    ...routing,
    ...useScopedSendState(scope),
    ...useScopedComposerDraft(routing.chatState?.currentUser?.id, scope),
    ...useChatShellState(),
    ...useComposerState(routing.chatState?.currentUser?.id),
  };
}
