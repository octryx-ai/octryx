import { text, useLocale } from "../../../i18n/index";
import { useState } from "react";
import type { ProjectOption } from "../../../chatOptionTypes";
import { useActiveWorkspace } from "../../../features/workspace/useActiveWorkspace";
import { KnowledgeBindingsPanel } from "./KnowledgeBindingsPanel";
import { KnowledgeChangesPanel } from "./KnowledgeChangesPanel";
import { KnowledgeEpisodePolicyPanel } from "./KnowledgeEpisodePolicyPanel";
import { KnowledgeMemoryPanel } from "./KnowledgeMemoryPanel";
import { KnowledgePackagesPanel } from "./KnowledgePackagesPanel";
import { StructuredGraphPanel } from "./StructuredGraphPanel";
import { StructuredProfilePanel } from "./StructuredProfilePanel";
import type { ProfileTarget } from "./structuredProfileModel";

// Admin › Knowledge: the Workspace knowledge pages, one page each, with the shared Workspace switch and
// server-side authorization.
export type KnowledgeAdminTab =
  | "knowledgePackages" | "knowledgeBindings" | "knowledgeChanges" | "knowledgeHandbook" | "knowledgeMemory"
  | "knowledgeEpisodes";

// The report and the profile share one page, so a finding opens its place in the profile and leads back.
function Handbook({ workspaceId }: { workspaceId: string }) {
  const [target, setTarget] = useState<ProfileTarget | null>(null);
  return (
    <div className="admin-panel__stack">
      <StructuredGraphPanel workspaceId={workspaceId} onOpenProfile={setTarget} />
      <StructuredProfilePanel workspaceId={workspaceId} target={target} />
    </div>
  );
}

function Section({ tab, workspaceId, projects }: { tab: KnowledgeAdminTab; workspaceId: string; projects: ProjectOption[] }) {
  switch (tab) {
    case "knowledgePackages":
      return <KnowledgePackagesPanel workspaceId={workspaceId} />;
    case "knowledgeBindings":
      return <KnowledgeBindingsPanel workspaceId={workspaceId} projects={projects} />;
    case "knowledgeChanges":
      return <KnowledgeChangesPanel workspaceId={workspaceId} />;
    case "knowledgeHandbook":
      return <Handbook workspaceId={workspaceId} />;
    case "knowledgeMemory":
      return <KnowledgeMemoryPanel workspaceId={workspaceId} />;
    case "knowledgeEpisodes":
      return <KnowledgeEpisodePolicyPanel workspaceId={workspaceId} />;
  }
}

export function KnowledgeAdminPage({ tab, projects }: { tab: KnowledgeAdminTab; projects: ProjectOption[] }) {
  const locale = useLocale();
  const [workspaceId] = useActiveWorkspace(projects);
  return (
    <div className="admin-users" style={{ gridTemplateColumns: "minmax(0, 1fr)" }}>
      {workspaceId ? (
        <Section key={`${tab}:${workspaceId}`} tab={tab} workspaceId={workspaceId} projects={projects} />
      ) : (
        <div className="admin-panel__empty-state">
          {projects.length ? text(locale, "Select a workspace to manage its knowledge.", "Wählen Sie einen Workspace aus, um sein Wissen zu verwalten.") : text(locale, "Create a workspace first.", "Erstellen Sie zuerst einen Workspace.")}
        </div>
      )}
    </div>
  );
}
