import { CodeMapPage, RepositoryPeerLink } from "./CodeMapPage";
import { lazy, Suspense } from "react";
import { ChooseWorkspaceLine } from "../../features/workspace/ChooseWorkspaceLine";
import { codingWorkspaceView } from "../workspaceDestinations";
import { useActiveWorkspace } from "../../features/workspace/useActiveWorkspace";
import type { ProjectOption } from "../../chatOptionTypes";
import { CodingAreaWorkspace } from "./CodingAreaWorkspace";
import { RepositoryPage } from "./repository/RepositoryPage";
import type { AdminTab } from "../../features/governance/adminPanelTypes.governance";
import "./repository/repositories.css";
import { LoadingState } from "../../layout/LoadingState";
import { text, useLocale } from "../../i18n/index";

const RepositoryList = lazy(async () => ({ default: (await import("./repository/RepositoryList")).RepositoryList }));

export function CodingWorkspaceEntry({ projects, initialWorkspaceId, canManageWork = false, onOpenAdminTab, openEngineering, isPlatformAdmin }: {
  openEngineering?: () => void;
  projects: ProjectOption[]; initialWorkspaceId: string; canManageWork?: boolean; isPlatformAdmin?: boolean;
  onOpenAdminTab?: (tab: AdminTab) => void;
}) {
  const locale = useLocale();
  const [workspaceId] = useActiveWorkspace(projects, initialWorkspaceId);
  const activeView = codingWorkspaceView(canManageWork);
  // The Workspace comes from the one global switch; no switch of its own here.
  if (activeView !== "work" && workspaceId && new URLSearchParams(window.location.search).get("coding_view") === "map") {
    return <div className="coding-entry"><CodeMapPage workspaceId={workspaceId} /></div>;
  }
  const workspaceControl = workspaceId ? <RepositoryPeerLink workspaceId={workspaceId} to="map" /> : null;
  // Who manages work sees Repositories as a page of the Work menu; a member sees the repository list alone.
  return <div className="coding-entry">
    {activeView === "work" ? <CodingAreaWorkspace projects={projects} initialWorkspaceId={initialWorkspaceId}
      onOpenAdminTab={onOpenAdminTab} openEngineering={isPlatformAdmin ? openEngineering : undefined} /> : workspaceId ? <Suspense fallback={
      <RepositoryPage controls={workspaceControl} busy><LoadingState label={text(locale, "repositories", "Repositorys")} /></RepositoryPage>
    }>
      <RepositoryList key={workspaceId} workspaceId={workspaceId} workspaceControl={workspaceControl} />
    </Suspense> : <RepositoryPage controls={workspaceControl}>
      <ChooseWorkspaceLine projects={projects} locale={locale} purpose={text(locale, "to see its repositories", "um seine Repositorys zu sehen")} />
    </RepositoryPage>}
  </div>;
}
