/** The address of a new chat in the Workspace, for Work pages whose next step starts in the chat. */
export const newChatHref = (workspaceId?: string | null) =>
  `/chat?new=true${workspaceId ? `&project_id=${encodeURIComponent(workspaceId)}` : ""}`;
