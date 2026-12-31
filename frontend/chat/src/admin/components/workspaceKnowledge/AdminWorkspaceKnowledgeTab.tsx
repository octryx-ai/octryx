import { text, useLocale } from "../../../i18n/index";
import type { ProjectOption } from "../../../chatOptionTypes";
import { useActiveWorkspace } from "../../../features/workspace/useActiveWorkspace";
import { KnowledgeConnectorsPanel } from "./KnowledgeConnectorsPanel";

export function AdminWorkspaceKnowledgeTab({ projects, isAdmin = false }: { projects: ProjectOption[]; isAdmin?: boolean }) {
  const locale = useLocale();
  const [workspaceId] = useActiveWorkspace(projects);

  return (
    // A shrinkable column keeps wide content inside the panel.
    <div className="admin-users" style={{ gridTemplateColumns: "minmax(0, 1fr)" }}>
      {!workspaceId ? (
        <div className="admin-panel__empty-state">
          {projects.length ? text(locale, "Select a workspace to see its sources.", "Wählen Sie einen Workspace aus, um seine Quellen zu sehen.") : text(locale, "Create a workspace first.", "Erstellen Sie zuerst einen Workspace.")}
        </div>
      ) : (
        <div className="admin-panel__stack">
          <KnowledgeConnectorsPanel key={workspaceId} workspaceId={workspaceId} isPlatformAdmin={isAdmin} />
        </div>
      )}
    </div>
  );
}
