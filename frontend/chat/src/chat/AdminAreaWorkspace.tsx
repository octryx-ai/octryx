import { writeback } from "../providers/workNavigation";
import { engineeringMenu } from "./coding/engineeringNavigation";
import { Suspense } from "react";

import { ChatErrorBoundary } from "./ChatErrorBoundary";
import type { AdminAreaKey } from "../features/navigation/adminPanelAreas";
import type { AdminTab } from "../features/governance/adminPanelTypes.governance";
import type { ChatState } from "../types";
import type { ProjectOption } from "../chatOptionTypes";
import { LoadingState } from "../layout/LoadingState";
import { AGENTS_AREA_ENTRIES } from "./agents/agentsAreaMenu";
import { AgentsNavIcon } from "./agents/AgentsAreaNav";
import type { AdminExternalNavEntry } from "../features/navigation/AdminExternalNav";
import { AdminPanelContainer as AdminPanelSlot } from "../features/navigation/AdminPanelContainer";
import { hasConnector } from "../features/connectors/connectorPresence";
import { useInstalledConnectors } from "../features/connectors/installedConnectors";
import { navGroupLabel } from "../features/navigation/navigationText";
import { text, useLocale, type Locale } from "../i18n/index";
import { RETURN_TO_CONNECTIONS } from "./navigation/adminReturn";

// A link: the icon of the Connections entries that open a page of another area.
const LINK_ICON = (
  <svg viewBox="0 0 20 20" aria-hidden="true">
    <path d="M8.5 11.5l3-3" /><path d="M7 9l-2 2a2.5 2.5 0 0 0 3.5 3.5l2-2" /><path d="M13 11l2-2a2.5 2.5 0 0 0-3.5-3.5l-2 2" />
  </svg>
);

type OpenArea = (area: "agents" | "help" | "work" | "coding", params?: Record<string, string>) => void;

// Repositories and write-back left the Work menu for Admin › Connections (until the connection page holds
// them as sections); they still open in their own component, with a link back to Admin › Connections above them.
// write-back exists only while its connector is installed.
function connectionPagesAsExternalNav(canWriteBack: boolean, onOpenArea?: OpenArea): AdminExternalNavEntry[] {
  const pages: AdminExternalNavEntry[] = [
    { group: "Connections", key: "coding:repositories", label: "Repositories", icon: LINK_ICON, position: "end",
      onSelect: () => onOpenArea?.("coding", { coding_view: "repositories", ...RETURN_TO_CONNECTIONS }) },
  ];
  if (canWriteBack && writeback) {
    pages.push({ group: "Connections", key: "work:writeback", label: writeback.label.en, icon: LINK_ICON, position: "end",
      onSelect: () => onOpenArea?.("work", { work_view: "writeback", ...RETURN_TO_CONNECTIONS }) });
  }
  return pages;
}

// The Agents pages of the one Agents menu (agents/agentsAreaMenu.ts), listed in the builder's sidebar.
function agentsPagesAsExternalNav(locale: Locale, onOpenArea?: OpenArea): AdminExternalNavEntry[] {
  return AGENTS_AREA_ENTRIES.flatMap((entry) => entry.host === "agents" ? [{
    group: navGroupLabel(locale, entry.group), key: `agents:${entry.key}`, label: text(locale, entry.label, entry.de),
    icon: <AgentsNavIcon navKey={entry.key} />,
    onSelect: () => onOpenArea?.("agents", { agents_view: entry.key }),
  }] : []);
}

type AdminAreaWorkspaceProps = {
  area: AdminAreaKey;
  activeBranding: ChatState["branding"];
  adminPanelInitialTab: AdminTab;
  pageVisit?: number;
  chatState: ChatState | null;
  currentUserId?: string;
  isAdmin?: boolean;
  onOpenAdminTab?: (tab: AdminTab) => void;
  loadState: (
    search: string,
    options?: { silent?: boolean; preserveTrace?: boolean },
  ) => Promise<void>;
  onApprovalStateChanged?: (sessionId?: string | null) => void;
  projects: ProjectOption[];
  // Opens a page of another component of the same area (the Agents pages beside the builder).
  onOpenArea?: OpenArea;
};

export function AdminAreaWorkspace({
  area,
  activeBranding,
  adminPanelInitialTab,
  pageVisit,
  chatState,
  currentUserId,
  isAdmin = true,
  onOpenAdminTab,
  loadState,
  onApprovalStateChanged,
  projects,
  onOpenArea,
}: AdminAreaWorkspaceProps) {
  const locale = useLocale();
  const installed = useInstalledConnectors(area === "admin" && isAdmin);
  // The setup guide is reached from the rail ("Setup n/7"), not from Admin's menu; Repositories
  // and write-back are views of Admin › Connections.
  const externalNav = isAdmin && area === "knowledge" && adminPanelInitialTab === "knowledge"
    ? engineeringMenu(locale, (coding_view) => onOpenArea?.("coding", { coding_view }))
    : area === "agents"
    ? agentsPagesAsExternalNav(locale, onOpenArea)
    : area === "admin"
      ? connectionPagesAsExternalNav(Boolean(writeback && hasConnector(installed, writeback.key)), onOpenArea)
      : undefined;
  return (
    <main className="admin-area-workspace">
      <Suspense fallback={<div className="admin-area-workspace__loading"><LoadingState label="this area" variant="page" /></div>}>
        <ChatErrorBoundary fallbackTitle="This page could not be displayed">
          <AdminPanelSlot
            area={area}
            branding={activeBranding}
            initialTab={adminPanelInitialTab}
            visit={pageVisit}
            projects={projects}
            currentUserId={currentUserId}
            isAdmin={isAdmin}
            onOpenAdminTab={onOpenAdminTab}
            externalNav={externalNav}
            onApprovalStateChanged={(sessionId?: string | null) => {
              onApprovalStateChanged?.(sessionId);
              if (!sessionId || sessionId !== chatState?.selectedSession?.id) {
                return;
              }
              void loadState(window.location.search, {
                silent: true,
                preserveTrace: true,
              });
            }}
          />
        </ChatErrorBoundary>
      </Suspense>
    </main>
  );
}
