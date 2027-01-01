import type { ProjectOption } from "../../chatOptionTypes";
import { useActiveWorkspace } from "../../features/workspace/useActiveWorkspace";
import { StatusLabel } from "../../layout/StatusLabel";
import { chatContextMismatch, type ChatContextSession, type WorkspaceContext } from "./chatWorkspaceContext";

function ContextName({ label, context }: { label: string; context: WorkspaceContext }) {
  return <span>{label}: <strong>{context.name}</strong> ({context.detail})</span>;
}

// Takes the same projects and fallback as the global switch, so both name the same active workspace.
export function ChatWorkspaceContextNotice({ selectedSession, projects, fallbackWorkspaceId }: {
  selectedSession: ChatContextSession | null | undefined;
  projects: ProjectOption[];
  fallbackWorkspaceId?: string | null;
}) {
  const [activeWorkspaceId] = useActiveWorkspace(projects, fallbackWorkspaceId);
  const mismatch = chatContextMismatch(selectedSession, activeWorkspaceId, projects);
  if (!mismatch) return null;
  return (
    <div className="chat-workspace-context" role="status" data-testid="chat-workspace-context">
      <StatusLabel label="Different context" tone="attention" />
      <ContextName label="This chat" context={mismatch.chat} />
      <ContextName label="Active" context={mismatch.active} />
      <span className="chat-workspace-context__hint">
        Sources and tools follow this chat’s context. Switching workspaces does not move it.
      </span>
    </div>
  );
}
