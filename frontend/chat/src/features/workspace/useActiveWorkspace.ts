import { useCallback, useEffect, useRef, useState, type MutableRefObject } from "react";
import {
  ACTIVE_WORKSPACE_EVENT,
  forgetWorkspacePreference,
  readStoredWorkspacePreference,
  readUrlWorkspaceId,
  resolveActiveWorkspaceId,
  setActiveWorkspaceUser,
  storeWorkspacePreference,
  type WorkspacePreference,
} from "./activeWorkspace";

type WorkspaceRef = { id: string; isDefault?: boolean; is_default?: boolean };

export function defaultWorkspaceIdOf(projects: WorkspaceRef[]): string {
  return projects.find((project) => project.isDefault || project.is_default)?.id || "";
}

// With several Workspaces and no default nothing is guessed.
export function automaticWorkspaceIdOf(projects: WorkspaceRef[]): string {
  return defaultWorkspaceIdOf(projects) || (projects.length === 1 ? projects[0].id : "");
}

function initialPreference(): WorkspacePreference {
  return readUrlWorkspaceId() || readStoredWorkspacePreference();
}

// A new chat never starts in an archived Workspace, though the chat on screen can live in one.
export function newChatWorkspaceId(projects: WorkspaceRef[], chatProjectId: string, allowGlobal = false): string {
  const known = (id: string | null | undefined) => Boolean(id) && projects.some((project) => project.id === id);
  const preference = initialPreference();
  if (preference === "" && allowGlobal) return "";
  if (preference && known(preference)) return preference;
  if (known(chatProjectId)) return chatProjectId;
  return automaticWorkspaceIdOf(projects);
}

// The global switch in another area does not otherwise re-render the chat shell.
export function useNewChatWorkspaceId(
  userId: string | null | undefined,
  projects: WorkspaceRef[],
  chatProjectId: string,
  allowGlobal = false,
): string {
  setActiveWorkspaceUser(userId);
  const [, setChoices] = useState(0);
  useEffect(() => {
    const onChange = () => setChoices((count) => count + 1);
    window.addEventListener(ACTIVE_WORKSPACE_EVENT, onChange);
    return () => window.removeEventListener(ACTIVE_WORKSPACE_EVENT, onChange);
  }, []);
  return newChatWorkspaceId(projects, chatProjectId, allowGlobal);
}

// Returns "" rather than guessing, so callers show an explicit "Select a workspace" state.
export function useActiveWorkspace(projects: WorkspaceRef[], fallbackId?: string | null) {
  const [preference, setPreference] = useState<WorkspacePreference>(initialPreference);

  useEffect(() => {
    const onChange = (event: Event) => setPreference((event as CustomEvent<string>).detail ?? "");
    const onPopState = () => setPreference(initialPreference());
    window.addEventListener(ACTIVE_WORKSPACE_EVENT, onChange);
    window.addEventListener("popstate", onPopState);
    return () => {
      window.removeEventListener(ACTIVE_WORKSPACE_EVENT, onChange);
      window.removeEventListener("popstate", onPopState);
    };
  }, []);

  const knownFallback = fallbackId && projects.some((project) => project.id === fallbackId) ? fallbackId : "";
  const workspaceId = resolveActiveWorkspaceId(projects, preference, knownFallback || automaticWorkspaceIdOf(projects));
  const shownId = useRef(workspaceId);
  shownId.current = workspaceId;
  const setWorkspaceId = useCallback((next: string) => {
    setPreference(next);
    storeWorkspacePreference(next, shownId.current);
  }, []);
  return [workspaceId, setWorkspaceId] as const;
}

type ChatWorkspace = {
  projects: WorkspaceRef[];
  selectedProjectId: string;
  setSelectedProjectId: (projectId: string) => void;
  hasSelectedSession: boolean;
  allowGlobalSelection: boolean;
};

// projects holds only active Workspaces; an archived chat Workspace never becomes the active one elsewhere.
const isKnown = (projects: WorkspaceRef[], id: string) => projects.some((project) => project.id === id);

function applyFirstPreference({
  projects, selectedProjectId, setSelectedProjectId, hasSelectedSession, allowGlobalSelection,
}: ChatWorkspace): void {
  const preference = initialPreference();
  const stale = Boolean(preference) && !isKnown(projects, preference as string);
  const preferred = resolveActiveWorkspaceId(projects, preference, null);
  const explicitGlobal = preference === "" && allowGlobalSelection;
  if ((preferred || explicitGlobal) && preferred !== selectedProjectId && !hasSelectedSession) {
    setSelectedProjectId(preferred);
  } else if (stale) {
    const start = isKnown(projects, selectedProjectId) ? selectedProjectId : automaticWorkspaceIdOf(projects);
    if (start) storeWorkspacePreference(start);
    else forgetWorkspacePreference();
  } else if (preference === null && isKnown(projects, selectedProjectId)) storeWorkspacePreference(selectedProjectId);
}

function storeChatSelection(projects: WorkspaceRef[], selectedProjectId: string, hasSelectedSession: boolean): void {
  // An existing session moves along only when it has a workspace, so its scope is never rewritten.
  const explicitNone = !selectedProjectId && !hasSelectedSession;
  if (((selectedProjectId && isKnown(projects, selectedProjectId)) || explicitNone)
    && selectedProjectId !== readStoredWorkspacePreference()) {
    storeWorkspacePreference(selectedProjectId);
  }
}

type OpenChat = ChatWorkspace & {
  chatVisible: boolean;
  sessionIsOpenChat: boolean;
  onLeaveSession?: (projectId: string) => void;
};

function followGlobalChoice(chat: OpenChat, previous: MutableRefObject<string>): void {
  if (!chat.selectedProjectId) return;
  if (!chat.hasSelectedSession) {
    previous.current = "";
    chat.setSelectedProjectId("");
  } else if (chat.chatVisible && chat.onLeaveSession) {
    previous.current = "";
    chat.onLeaveSession("");
  }
}

function followWorkspaceChoice(next: string, chat: OpenChat, previous: MutableRefObject<string>): void {
  if (!next) {
    if (chat.allowGlobalSelection) followGlobalChoice(chat, previous);
    return;
  }
  if (!isKnown(chat.projects, next)) return;
  if (!chat.hasSelectedSession) {
    if (next === previous.current) return;
    previous.current = next;
    chat.setSelectedProjectId(next);
  } else if (chat.chatVisible && chat.onLeaveSession && (next !== chat.selectedProjectId || !chat.sessionIsOpenChat)) {
    previous.current = next;
    chat.onLeaveSession(next);
  }
}

// The bootstrap's first value never overwrites an earlier explicit choice; a choice elsewhere moves only a new, unstarted chat.
export function useChatWorkspaceSync(
  userId: string | null | undefined,
  selectedProjectId: string,
  setSelectedProjectId: (projectId: string) => void,
  projects: WorkspaceRef[],
  hasSelectedSession: boolean,
  allowGlobalSelection = false,
  chatVisible = false,
  onLeaveSession?: (projectId: string) => void,
  // False while the address already asks for another chat (still loading, or its load failed): the session on screen
  // then no longer decides the active Workspace.
  sessionIsOpenChat = true,
) {
  setActiveWorkspaceUser(userId);
  const bootstrapped = useRef(false);
  const previous = useRef(selectedProjectId);

  useEffect(() => {
    if (!projects.length || !userId) return;
    if (!bootstrapped.current) {
      bootstrapped.current = true;
      previous.current = selectedProjectId;
      applyFirstPreference({ projects, selectedProjectId, setSelectedProjectId, hasSelectedSession, allowGlobalSelection });
      return;
    }
    if (hasSelectedSession && !sessionIsOpenChat) {
      // Still the old chat's Workspace: when its replacement fails to load, that is no change to store later.
      previous.current = selectedProjectId;
      return;
    }
    if (selectedProjectId !== previous.current) storeChatSelection(projects, selectedProjectId, hasSelectedSession);
    previous.current = selectedProjectId;
  }, [allowGlobalSelection, hasSelectedSession, projects, selectedProjectId, sessionIsOpenChat, setSelectedProjectId, userId]);

  useEffect(() => {
    if (!chatVisible || !hasSelectedSession || !sessionIsOpenChat || !selectedProjectId || !userId) return;
    if (!projects.some((project) => project.id === selectedProjectId)) return;
    if (readStoredWorkspacePreference() !== selectedProjectId) storeWorkspacePreference(selectedProjectId);
  }, [chatVisible, hasSelectedSession, projects, selectedProjectId, sessionIsOpenChat, userId]);

  useEffect(() => {
    const onChange = (event: Event) => followWorkspaceChoice((event as CustomEvent<string>).detail || "", {
      projects, selectedProjectId, setSelectedProjectId, hasSelectedSession, allowGlobalSelection,
      chatVisible, sessionIsOpenChat, onLeaveSession,
    }, previous);
    window.addEventListener(ACTIVE_WORKSPACE_EVENT, onChange);
    return () => window.removeEventListener(ACTIVE_WORKSPACE_EVENT, onChange);
  }, [allowGlobalSelection, chatVisible, hasSelectedSession, onLeaveSession, projects, selectedProjectId, sessionIsOpenChat,
    setSelectedProjectId]);
}
