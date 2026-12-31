import { useContext, type ReactNode } from "react";
import { useAnyWorkspaceAdmin, useWorkspaceAdmin } from "../features/workspace/useWorkspaceAdmin";
import type { ProjectOption } from "../chatOptionTypes";
import { PageFinderContext, type PageMatch, type WorkspaceAdminRight } from "../features/extensions/pageFinder";
import type { AdminTab } from "../features/governance/adminPanelTypes.governance";
import { isAdminAreaKey, type AdminAreaKey } from "../features/navigation/adminPanelAreas";
import { activeWorkspaceUser } from "../features/workspace/activeWorkspace";
import { useActiveWorkspace } from "../features/workspace/useActiveWorkspace";
import type { WorkspaceArea } from "../features/workspace/workspaceAreas";
import { Host, type Access } from "./shortcutContext";
import { openPersonalTab } from "./devices/personalSettingsTab";

type Props = Access & {
  projects: ProjectOption[];
  fallbackWorkspaceId?: string | null;
  navigate: (area: WorkspaceArea, params?: Record<string, string>) => void;
  openTab: (tab: AdminTab, area: AdminAreaKey) => void;
  children: ReactNode;
};

export function ShortcutHost(props: Props) {
  return useContext(PageFinderContext) ? <ConnectedShortcuts {...props} /> : <>{props.children}</>;
}

// The server's answer for this user and Workspace, as in the admin menus. Unknown, pending and failed all mean "none".
function useWorkspaceAdminRight(isAdmin: boolean, workspaceId: string | null): WorkspaceAdminRight {
  const userId = activeWorkspaceUser();
  const known = userId !== "";
  // Only this Workspace is passed on, so the answer can never be about another default Workspace.
  const active = useWorkspaceAdmin(isAdmin, workspaceId ? [{ id: workspaceId }] : [], known, userId);
  const any = useAnyWorkspaceAdmin(isAdmin, known, userId);
  if (active && workspaceId) return "active";
  return any ? "any" : "none";
}

function ConnectedShortcuts({ children, projects, fallbackWorkspaceId, navigate, openTab, ...access }: Props) {
  const [active] = useActiveWorkspace(projects, fallbackWorkspaceId);
  const workspaceId = active && projects.some(({ id }) => id === active) ? active : null;
  const workspaceAdmin = useWorkspaceAdminRight(access.isAdmin, workspaceId);
  function open({ area, params }: PageMatch) {
    // The finder only accepts routes in the host's allowlist. Use the same controllers as the area menus.
    // Agents has both kinds of page: builder pages by `tab`, the member pages by `agents_view`.
    if (isAdminAreaKey(area) && params.tab) return openTab(params.tab as AdminTab, area);
    if (area === "personal") {
      const { tab } = params;
      if (tab !== "profile" && tab !== "devices" && tab !== "notifications") return;
      openPersonalTab(tab);
    }
    navigate(area, params);
  }
  return <Host.Provider value={{ ...access, workspaceId, workspaceAdmin, open }}>{children}</Host.Provider>;
}
