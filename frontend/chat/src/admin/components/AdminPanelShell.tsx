import { useState, type ReactNode } from "react";
import { areaWithWorkspace, useActiveWorkspaceName } from "../../features/workspace/activeWorkspaceName";
import { AdminHeaderSlotContext } from "../../features/shell/adminHeaderSlotContext";
import {
  resolveAdminSidebarTab,
  type AdminAreaKey,
  type AdminPlatformFeatures,
} from "../../features/navigation/adminPanelAreas";
import { getAdminAreaTabGroups } from "../../features/navigation/adminPanelAreaTabGroups";
import { areaSectionLabel, areaTitle, localizedTabGroups, navGroupLabel, tabPurpose } from "../../features/navigation/navigationText";
import type { AdminTab } from "../../features/governance/adminPanelTypes.governance";
import { ADMIN_PAGE_PURPOSE } from "../config/pagePurpose";
import { PageHeader } from "../../layout/PageHeader";
import type { AdminExternalNavEntry } from "../../features/navigation/AdminExternalNav";
import { text, useLocale } from "../../i18n/index";
import { AdminEntryTabs } from "./AdminEntryTabs";
import { AdminPanelSidebar } from "./AdminPanelSidebar";

const SIDEBAR_COLLAPSED_STORAGE_KEY = "octryx.admin.sidebarCollapsed";
let sidebarCollapsedMemoryPreference = false;
let hasSidebarCollapsedMemoryPreference = false;

function readSidebarCollapsedPreference(): boolean {
  if (typeof window === "undefined") return false;
  if (hasSidebarCollapsedMemoryPreference) return sidebarCollapsedMemoryPreference;
  try {
    const storedPreference = window.localStorage.getItem(SIDEBAR_COLLAPSED_STORAGE_KEY);
    if (storedPreference === "true" || storedPreference === "false") {
      sidebarCollapsedMemoryPreference = storedPreference === "true";
      hasSidebarCollapsedMemoryPreference = true;
    }
    return sidebarCollapsedMemoryPreference;
  } catch {
    return sidebarCollapsedMemoryPreference;
  }
}

function storeSidebarCollapsedPreference(collapsed: boolean) {
  sidebarCollapsedMemoryPreference = collapsed;
  hasSidebarCollapsedMemoryPreference = true;

  if (typeof window === "undefined") return;
  try {
    window.localStorage.setItem(SIDEBAR_COLLAPSED_STORAGE_KEY, String(collapsed));
  } catch {
    // The visible navigation state still updates when persistent storage is unavailable.
  }
}

// The sidebar's collapsed state, remembered across visits.
function useSidebarCollapsed() {
  const [sidebarCollapsed, setSidebarCollapsed] = useState(
    readSidebarCollapsedPreference,
  );
  function toggleSidebarCollapsed() {
    setSidebarCollapsed((current) => {
      const next = !current;
      storeSidebarCollapsedPreference(next);
      return next;
    });
  }
  return { sidebarCollapsed, toggleSidebarCollapsed };
}

// Areas whose pages follow the active Workspace; their head writes it out ("Knowledge · Test"). Admin
// and Operations are platform-wide and show no Workspace.
const WORKSPACE_AREAS = new Set<AdminAreaKey>(["knowledge", "agents", "workflows"]);

type TabGroups = ReturnType<typeof getAdminAreaTabGroups>;

type AdminPanelShellProps = {
  area?: AdminAreaKey;
  onClose?: () => void;
  tab: AdminTab;
  setTab: (tab: AdminTab) => void;
  currentTabLabel: string;
  isAdmin?: boolean;
  features?: AdminPlatformFeatures;
  // Platform admin, or admin/owner of the active Workspace (shows the Workspace-admin entries such as Costs).
  canAdminWorkspace?: boolean;
  // Platform admin, or admin/owner of any Workspace (shows Compliance audit).
  canAdminAnyWorkspace?: boolean;
  // Entries that open a page in another component of the same area (AdminExternalNav.tsx).
  externalNav?: AdminExternalNavEntry[];
  children: ReactNode;
};

// The label of the group holding the open page (or its parent entry), else the area's title.
function activeGroupLabelOf(groups: TabGroups, sidebarTab: AdminTab, tab: AdminTab, fallback: string) {
  return groups.find((group) =>
    group.tabs.some(
      (entry) =>
        entry.id === sidebarTab || entry.children?.some((child) => child.id === tab),
    ),
  )?.label || fallback;
}

export function AdminPanelShell({
  area = "admin", onClose, tab, setTab, currentTabLabel, isAdmin = true, features, canAdminWorkspace = isAdmin,
  canAdminAnyWorkspace = canAdminWorkspace, externalNav = [], children,
}: AdminPanelShellProps) {
  const locale = useLocale();
  const { sidebarCollapsed, toggleSidebarCollapsed } = useSidebarCollapsed();
  const [headerSlot, setHeaderSlot] = useState<HTMLDivElement | null>(null);
  const workspaceName = useActiveWorkspaceName();
  const engineering = tab === "knowledge" && area === "knowledge" && isAdmin && externalNav.some((item) => item.key === "coding:knowledge");
  const title = engineering ? "Coding" : areaTitle(locale, area);
  // Admin's menu is its seven entries; external pages (Repositories, source write-back) are views of
  // Connections instead of menu entries.
  const entryArea = area === "admin";
  const visibleTabGroups = engineering ? [] : localizedTabGroups(locale, area,
    getAdminAreaTabGroups(area, isAdmin, features, canAdminWorkspace, canAdminAnyWorkspace));
  // A hidden page (e.g. the workflow designer under Workflows) keeps its parent entry selected.
  const sidebarTab = resolveAdminSidebarTab(area, tab);
  const activeGroupLabel = navGroupLabel(locale, activeGroupLabelOf(visibleTabGroups, sidebarTab, tab, title));
  // A group named like its area ("Betrieb" in "Betrieb") is said once.
  const eyebrow = entryArea || engineering || activeGroupLabel === title ? title : `${title} · ${activeGroupLabel}`;

  const panel = (
      <div
        className={["admin-panel admin-panel--workspace admin-panel--area", `admin-panel--${area}`,
          sidebarCollapsed ? "admin-panel--sidebar-collapsed" : ""].filter(Boolean).join(" ")}
        onClick={(e) => e.stopPropagation()}
      >
        <AdminPanelSidebar sectionLabel={engineering ? "Coding" : areaSectionLabel(locale, area)} title={title}
          fullTitle={WORKSPACE_AREAS.has(area) ? areaWithWorkspace(title, workspaceName) : title}
          collapsed={sidebarCollapsed} onToggle={toggleSidebarCollapsed} groups={visibleTabGroups}
          externalNav={entryArea ? [] : externalNav} tab={tab} sidebarTab={sidebarTab} setTab={setTab} />

        <ShellHeader eyebrow={eyebrow} tab={tab}
          currentTabLabel={currentTabLabel} setHeaderSlot={setHeaderSlot} onClose={onClose} />

        <ShellBody entryArea={entryArea} tab={tab} setTab={setTab} isAdmin={isAdmin} features={features}
          externalNav={externalNav} headerSlot={headerSlot}>{children}</ShellBody>
      </div>
  );

  if (!onClose) {
    return panel;
  }

  return (
    <div
      className="admin-panel-backdrop admin-panel-backdrop--workspace"
      onClick={onClose}
    >
      {panel}
    </div>
  );
}

function ShellHeader({ eyebrow, tab, currentTabLabel, setHeaderSlot, onClose }: {
  eyebrow: string; tab: AdminTab; currentTabLabel: string; setHeaderSlot: (node: HTMLDivElement | null) => void;
  onClose?: () => void;
}) {
  const locale = useLocale();
  return (
  <div className="admin-panel__header">
    <PageHeader eyebrow={eyebrow} title={currentTabLabel}
      purpose={tabPurpose(locale, tab, ADMIN_PAGE_PURPOSE[tab])} actionsRef={setHeaderSlot}
      trailing={onClose ? (
      <button
        type="button"
        className="admin-panel__close-btn"
        onClick={onClose}
        aria-label={text(locale, "Close settings", "Einstellungen schließen")}
      >
        <svg viewBox="0 0 20 20" aria-hidden="true">
          <path d="M5 5L15 15M15 5L5 15" />
        </svg>
      </button>
    ) : null} />
  </div>

  );
}

type BodyProps = Pick<AdminPanelShellProps, "tab" | "setTab" | "isAdmin" | "features" | "children"> & {
  entryArea: boolean; externalNav: AdminExternalNavEntry[]; headerSlot: HTMLDivElement | null;
};

function ShellBody({ entryArea, tab, setTab, isAdmin, features, externalNav, headerSlot, children }: BodyProps) {
  return (
    <div className="admin-panel__body">
      {entryArea ? (
        <AdminEntryTabs tab={tab} setTab={setTab} isAdmin={isAdmin} features={features}
          externalKeys={externalNav.map((entry) => entry.key)}
          onExternal={(key) => externalNav.find((entry) => entry.key === key)?.onSelect()} />
      ) : null}
      <AdminHeaderSlotContext.Provider value={headerSlot}>{children}</AdminHeaderSlotContext.Provider>
    </div>
  );
}
