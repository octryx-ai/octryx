import { AdminPanelShell } from "./components/AdminPanelShell";
import {
  useAdminPanelControllers,
  useAdminPanelCore,
  useAdminPanelDerived,
} from "./hooks/useAdminPanelContainerCore";
import { AdminPanelTabContent } from "./AdminPanelTabContent";
import {
  resolveAdminAreaForTab,
  WORKSPACE_ADMIN_ENTRY_AREAS,
  ANY_WORKSPACE_ADMIN_ENTRY_AREAS,
} from "../features/navigation/adminPanelAreas";
import { AdminNavigationContext } from "../features/navigation/adminNavigation";
import { resolveAdminEntryTab } from "../features/navigation/adminEntries";
import { areaTabLabel } from "../features/navigation/navigationText";
import { useLocale } from "../i18n/index";
import { useAnyWorkspaceAdmin, useWorkspaceAdmin } from "./components/operations/useWorkspaceAdmin";
import type { AdminTab } from "../features/governance/adminPanelTypes.governance";
import type { AdminPanelProps } from "../features/navigation/adminPanelContract";

export function AdminPanelContainer({
  area = "admin",
  onClose,
  branding,
  initialTab = "projects",
  visit = 0,
  projects,
  currentUserId,
  isAdmin = true,
  onOpenAdminTab,
  onApprovalStateChanged,
  externalNav,
}: AdminPanelProps) {
  const core = useAdminPanelCore(area, initialTab, isAdmin, visit);
  const { tab, setTab } = core;
  const closePanel = onClose ?? (() => {});
  const brandingEnabled = branding?.enabled === true;
  const controllers = useAdminPanelControllers(core, onApprovalStateChanged);
  const derived = useAdminPanelDerived(core, controllers, { onClose: closePanel, projects, currentUserId });
  const pageLabel = areaTabLabel(useLocale(), area, tab) ?? derived.currentTabLabel;

  // Workspace-admin entries (Operations › Costs, Knowledge › Sources): platform admins, and admins/owners of the
  // active Workspace.
  const canAdminWorkspace = useWorkspaceAdmin(isAdmin, projects, WORKSPACE_ADMIN_ENTRY_AREAS.has(area), currentUserId);
  const canAdminAnyWorkspace = useAnyWorkspaceAdmin(isAdmin, ANY_WORKSPACE_ADMIN_ENTRY_AREAS.has(area), currentUserId);
  const openAdminTab = (requested: AdminTab) => {
    const target = resolveAdminEntryTab(requested);
    if (resolveAdminAreaForTab(target) === area || !onOpenAdminTab) setTab(target);
    else onOpenAdminTab(target);
  };

  return (
    <AdminNavigationContext.Provider value={{ openAdminTab, visit: core.openedVisit }}>
    <AdminPanelShell
      area={area}
      onClose={onClose}
      tab={tab}
      setTab={openAdminTab}
      currentTabLabel={pageLabel}
      isAdmin={isAdmin}
      features={{ branding: brandingEnabled }}
      canAdminWorkspace={canAdminWorkspace}
      canAdminAnyWorkspace={canAdminAnyWorkspace}
      externalNav={externalNav}
    >
      <AdminPanelTabContent
        derived={derived}
        loadingTab={core.loadingTab}
        tabError={core.tabError}
        onRetry={() => void controllers.loadTab(tab)}
        tab={tab}
        projects={projects}
        brandingEnabled={brandingEnabled}
        isAdmin={isAdmin}
        currentUserId={currentUserId}
      />
    </AdminPanelShell>
    </AdminNavigationContext.Provider>
  );
}
