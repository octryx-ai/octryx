import type { ProjectOption } from "../../chatOptionTypes";
import type { SelectedSession } from "../../chatThreadTypes";

export type ChatContextSession = Pick<SelectedSession, "id" | "projectId" | "projectName">;
export type WorkspaceContext = { name: string; detail: string };

function workspaceContext(id: string, projects: ProjectOption[], fallbackName: string): WorkspaceContext {
  const project = projects.find((entry) => entry.id === id);
  // Without the server's flag (an archived workspace is not listed) neither private nor shared is claimed.
  const detail = project?.private === true
    ? "private workspace"
    : project?.private === false ? "shared workspace" : "workspace";
  return { name: project?.name || fallbackName || "Another workspace", detail };
}

// null: nothing to tell apart, or the chat carries no scope metadata.
export function chatContextMismatch(
  session: ChatContextSession | null | undefined,
  activeWorkspaceId: string,
  projects: ProjectOption[],
): { chat: WorkspaceContext; active: WorkspaceContext } | null {
  if (!session || session.projectId === undefined) return null;
  const chatWorkspaceId = session.projectId || "";
  if (chatWorkspaceId === activeWorkspaceId) return null;
  return {
    chat: chatWorkspaceId
      ? workspaceContext(chatWorkspaceId, projects, session.projectName)
      : { name: "Global", detail: "no workspace" },
    active: activeWorkspaceId
      ? workspaceContext(activeWorkspaceId, projects, "")
      : { name: "None", detail: "no workspace selected" },
  };
}
