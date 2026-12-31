// What the Chat area opens when the user goes back to it: the chat that is still loaded, named in the address, or a
// new chat when the user has moved to another Workspace meanwhile.
import { useEffect, useRef } from "react";

import { buildChatSearch } from "../features/shell/appHelpers";
import {
  readStoredWorkspacePreference,
  readUrlWorkspaceId,
  storeWorkspacePreference,
  type WorkspacePreference,
} from "../features/workspace/activeWorkspace";
import type { LoadOptions } from "./chatBootstrapTypes";
import { openChatId } from "./sendOwnership";

type LoadedSession = { id: string; projectId?: string | null };
type SeenChat = { sessionId: string; workspaceId: string | null };

/** `newChatSearch` is set when the loaded chat belongs to another Workspace: that address must also be loaded. */
export type ChatReturn = { sessionId: string | null; newChatSearch: string | null };

type ChatReturnArgs = {
  chatVisible: boolean;
  session: LoadedSession | null | undefined;
  projects: { id: string }[];
  allowGlobal: boolean;
  runtimeTargetId: string;
  loadState: (search: string, options?: LoadOptions) => Promise<unknown>;
  setSelectedProjectId: (projectId: string) => void;
};

// null: no usable choice (none made, a Workspace that is gone, or Global without the right to it).
function chosenWorkspace(projects: { id: string }[], allowGlobal: boolean): WorkspacePreference {
  const preference = readUrlWorkspaceId() || readStoredWorkspacePreference();
  if (preference === "") return allowGlobal ? "" : null;
  return projects.some((project) => project.id === preference) ? preference : null;
}

export function useChatReturn({
  chatVisible, session, projects, allowGlobal, runtimeTargetId, loadState, setSelectedProjectId,
}: ChatReturnArgs) {
  const seen = useRef<SeenChat | null>(null);

  // No dependencies: the choice lives in the address and the storage, not in React state. A chat that only stays on
  // screen until another one has loaded was not shown under the new choice.
  useEffect(() => {
    if (chatVisible && session && openChatId(session.id) === session.id) {
      seen.current = { sessionId: session.id, workspaceId: chosenWorkspace(projects, allowGlobal) };
    }
  });

  const chatReturn = (): ChatReturn => {
    if (!session) return { sessionId: null, newChatSearch: null };
    const chosen = chosenWorkspace(projects, allowGlobal);
    const own = session.projectId || "";
    // A chat without a Workspace, or in an archived one, never makes its own the active one. It stays open as long as
    // the choice is still the one it was last shown under.
    const ownIsActive = projects.some((project) => project.id === own);
    const unchanged = !ownIsActive && seen.current?.sessionId === session.id && seen.current.workspaceId === chosen;
    if (chosen === null || chosen === own || unchanged) return { sessionId: session.id, newChatSearch: null };
    return {
      sessionId: null,
      newChatSearch: buildChatSearch({ newThread: true, projectId: chosen, runtimeTargetId }),
    };
  };

  // A choice only the address of another area names would be gone with that address, so it is stored before Chat opens.
  // Storing it also moves an unsent chat there (useChatWorkspaceSync).
  const keepChoice = () => {
    if (chatVisible) return;
    const chosen = chosenWorkspace(projects, allowGlobal);
    if (chosen !== null && chosen !== readStoredWorkspacePreference()) storeWorkspacePreference(chosen);
  };

  const loadNewChat = (search: string) => {
    const projectId = new URLSearchParams(search).get("project_id");
    void loadState(search, projectId ? undefined : {
      onApplied: () => {
        // Global: the bootstrap starts in the default Workspace. A chat opened meanwhile keeps its own.
        if (new URLSearchParams(window.location.search).get("new") === "true") setSelectedProjectId("");
      },
    });
  };

  return { chatReturn, keepChoice, loadNewChat };
}
