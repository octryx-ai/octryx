import { writeback } from "../../providers/workNavigation";
import { AreaTitle } from "../workspace/AreaTitle";
import { SegmentedTabs } from "../../layout/SegmentedTabs";
import { WorkAccessContext } from "./workAccess";

import type { ProjectOption } from "../../chatOptionTypes";
import type { WorkNavKey } from "./workTypes";
import { WorkBoard, WorkTable } from "./WorkAreaViews";
import type { AdminTab } from "../../features/governance/adminPanelTypes.governance";
import { WorkItemDetailPanel } from "./WorkItemDetailPanel";
import { workItemPageHref } from "./workDetailLink";
import { WorkItemDetailPending } from "./WorkItemDetailPending";
import { providerWork } from "../providers/installedWork";
import { WorkPlansPage } from "./WorkPlansPage";
import { workNavItem } from "./WorkNav";
import { WorkAreaNav } from "./WorkAreaNav";
import { WorkRefreshButton } from "./WorkRefreshButton";
import { workGroupText, workPageText } from "./workNavText";
import type { WorkEmptyAction } from "./workEmptyStates";
import { EMPTY_WORK_FILTERS } from "./workUtils";
import { text, useLocale } from "../../i18n/index";
import { workAreaGroup } from "./workAreaMenu";
import type { WorkItemsMode } from "./workNavRedirects";
import { WorkFiltersBar } from "./WorkFilters";
import { WorkIntakePage } from "./intake/WorkIntakePage";
import { useActiveWorkspace } from "../../features/workspace/useActiveWorkspace";
import { hasConnector } from "../../features/connectors/connectorPresence";
import { InstalledConnectorsNotice } from "../../features/connectors/InstalledConnectorsNotice";
import { ChooseWorkspaceLine } from "../../features/workspace/ChooseWorkspaceLine";
import { PageHeader } from "../../layout/PageHeader";
import { WorkProblemsLine } from "./WorkProblemsLine";
import { LoadingState } from "../../layout/LoadingState";
import { WorkMyWorkPanel, WorkScopeSwitch } from "./myWork/WorkMyWork";
import { WorkRunsPage } from "./WorkRunsPage";
import { WorkEpicsPage } from "./WorkEpicsPage";
import { WorkspaceOutcomeSection } from "./WorkOutcome";
import { WorkspaceTrendsSection } from "./WorkTrends";
import { WorkFlowsPage } from "./flows/WorkFlowsPage";
import type { PluginViewer } from "../../features/plugins/usePluginFrame";
import { WorkPluginPage } from "./WorkPluginPage";
import { useWorkAreaItems, useWorkAreaNavigation } from "./useWorkAreaState";

type WorkAreaWorkspaceProps = {
  projects: ProjectOption[];
  // The chat's selected Workspace; applies while the user has made no Workspace choice of their own.
  initialWorkspaceId?: string | null;
  // Opens an admin-shell page such as Automation → Connectors.
  onOpenAdminTab?: (tab: AdminTab) => void;
  // Who looks (a plugin page's context.user).
  viewer?: PluginViewer;
  // False for a Workspace member without the Work role: reads Work, never sees what configures or starts it.
  canManageWork?: boolean;
};

type WorkAreaNavigation = ReturnType<typeof useWorkAreaNavigation>;
type WorkAreaItems = ReturnType<typeof useWorkAreaItems>;
type WorkAreaPartProps = {
  nav: WorkAreaNavigation;
  view: WorkAreaItems;
  projects: ProjectOption[];
  workspaceId: string;
  workspaceName: string;
  onOpenAdminTab?: (tab: AdminTab) => void;
};

export function WorkAreaWorkspace({ projects, initialWorkspaceId, onOpenAdminTab, viewer, canManageWork = true }:
  WorkAreaWorkspaceProps) {
  const [workspaceId] = useActiveWorkspace(projects, initialWorkspaceId);
  const workspaceName = projects.find((project) => project.id === workspaceId)?.name ?? "";
  const nav = useWorkAreaNavigation(workspaceId, canManageWork, onOpenAdminTab);
  const view = useWorkAreaItems(workspaceId, nav.data, nav, projects.length > 0);
  const { sidebarCollapsed, plugin } = nav;
  const { pluginEntry } = plugin;

  return (
    <WorkAccessContext.Provider value={canManageWork}>
    <main className={`work-area ${sidebarCollapsed ? "work-area--sidebar-collapsed" : ""}`}>
      <WorkAreaSidebar nav={nav} canManageWork={canManageWork} />

      {pluginEntry ? (
        <WorkPluginPage entry={pluginEntry} workspaceId={workspaceId ?? null} viewer={viewer} />
      ) : (
      <WorkAreaMainSection nav={nav} view={view} projects={projects} workspaceId={workspaceId}
        workspaceName={workspaceName} onOpenAdminTab={onOpenAdminTab} />
      )}
    </main>
    </WorkAccessContext.Provider>
  );
}

function WorkAreaSidebar({ nav, canManageWork }: {
  nav: WorkAreaNavigation;
  canManageWork: boolean;
}) {
  const { sidebarCollapsed, toggleSidebarCollapsed, activeNav, setActiveNav } = nav;
  const { pluginGroups, pluginEntry, pluginPage, setPluginPage } = nav.plugin;
  const locale = useLocale();
  return (
    <aside className="work-area__sidebar">
      <div className="work-area__brand">
        <div>
          <div className="work-area__eyebrow">{text(locale, "Area", "Bereich")}</div>
          <AreaTitle area={text(locale, "Work", "Arbeit")} className="work-area__title" />
        </div>
        <button type="button" className="work-area__collapse" onClick={toggleSidebarCollapsed} aria-expanded={!sidebarCollapsed}
          aria-label={sidebarCollapsed ? text(locale, "Expand Work navigation", "Arbeitsnavigation ausklappen")
            : text(locale, "Collapse Work navigation", "Arbeitsnavigation einklappen")}
          title={sidebarCollapsed ? text(locale, "Expand navigation", "Navigation ausklappen")
            : text(locale, "Collapse navigation", "Navigation einklappen")}>
          <svg viewBox="0 0 20 20" aria-hidden="true">
            <path d={sidebarCollapsed ? "M7 5l5 5-5 5" : "M13 5l-5 5 5 5"} />
          </svg>
        </button>
      </div>
      <WorkAreaNav host="work" activeKey={activeNav} onSelectLocal={(key) => { setPluginPage(null); setActiveNav(key as WorkNavKey); }}
        plugins={pluginGroups} activePlugin={pluginEntry ? pluginPage : null} onOpenPlugin={setPluginPage}
        canManage={canManageWork} />
    </aside>
  );
}

function WorkAreaMainSection({ nav, view, projects, workspaceId, workspaceName, onOpenAdminTab }: WorkAreaPartProps) {
  const { activeNav, itemsMode, setItemsMode, filters, setFilters, reloadToken, refreshAll } = nav;
  const { items, workflows, loading, error, refresh } = nav.data;
  const { myWork, options, assigneeLabels, detail, setDetailRevision, selectedItem, selfLoading, asPage, ready } = view;
  const locale = useLocale();
  // The write-back page is named after its connector only once that is known to be installed.
  const page = activeNav === "writeback" && !writebackPage(nav.installed)
    ? { label: text(locale, "Write-back", "Zurückschreiben"), purpose: null }
    : workPageText(locale, workNavItem(activeNav));
  const area = text(locale, "Work", "Arbeit");
  // A page outside the Work menu (write-back, opened from Admin › Connections since E6) has no menu group.
  const menuGroup = workAreaGroup("work", activeNav);
  // Plans and Runs carry the refresh in their list head; an item opened as a page hides that list.
  const listRefreshes = !asPage && (activeNav === "changePlans" || activeNav === "runs");
  return (
    <section className="work-area__main">
      <PageHeader eyebrow={menuGroup ? `${area} · ${workGroupText(locale, menuGroup)}` : area} title={page.label} purpose={page.purpose}
        secondary={listRefreshes ? null : <WorkRefreshButton loading={loading} onRefresh={refreshAll} />} />
      {workspaceId ? <WorkProblemsLine workspaceId={workspaceId} reloadKey={reloadToken} /> : null}

      <div className="work-area__body">
        {activeNav === "board" ? (
          <div className="work-items__toolbar">
            <SegmentedTabs label={text(locale, "Work items view", "Ansicht der Vorgänge")} idPrefix="work-items-view" panelId={view.showItems ? `work-items-view-panel-${itemsMode}` : undefined} value={itemsMode}
              onChange={(key) => setItemsMode(key as WorkItemsMode)}
              tabs={[{ key: "board", label: "Board" }, { key: "table", label: text(locale, "Table", "Tabelle") }]} />
            {items.length > 0 ? <WorkScopeSwitch myWork={myWork} /> : null}
            {items.length > 0 ? (
              <WorkFiltersBar filters={filters} setFilters={setFilters} options={options} projects={projects}
                assigneeLabels={assigneeLabels} workflows={workflows} />
            ) : null}
          </div>
        ) : null}
        {error && !selfLoading ? <div className="work-area__error" role="alert">{error}</div> : null}
        {loading && !selfLoading && (!ready || activeNav === "writeback") ? <LoadingState label={text(locale, "work items", "Vorgänge")} variant="cards" rows={6} onRetry={() => void refresh()} /> : null}
        {asPage && selectedItem ? (
          <WorkItemDetailPanel item={selectedItem} workflows={workflows} onClose={detail.close} mode="page"
            projects={projects} onItemChanged={() => { setDetailRevision((value) => value + 1); void refresh(); }}
            focusPlanId={detail.selectedPlanId} onSelectPlan={detail.selectPlanVersion} onPlansChanged={detail.markPlansChanged} />
        ) : null}
          <WorkAreaContentGrid
            nav={nav}
            view={view}
            projects={projects}
            workspaceId={workspaceId}
            workspaceName={workspaceName}
            onOpenAdminTab={onOpenAdminTab}
          />
      </div>
    </section>
  );
}

function WorkItemsPanel({ nav, view }: Pick<WorkAreaPartProps, "nav" | "view">) {
  const { itemsMode, filters, setFilters } = nav;
  const { hasIntakes, workflows } = nav.data;
  const { myWork, filteredItems, detail, gap } = view;
  const onEmptyAction = (action: WorkEmptyAction) =>
    (action === "resetFilters" ? setFilters(EMPTY_WORK_FILTERS) : view.onEmptyAction(action));
  return (
    <div id={`work-items-view-panel-${itemsMode}`} role="tabpanel" aria-labelledby={`work-items-view-tab-${itemsMode}`}>
      {itemsMode === "board" ? (
        <WorkBoard items={filteredItems} hasIntakes={hasIntakes} onOpenItem={detail.openItem} workflows={workflows}
          gap={gap} onEmptyAction={onEmptyAction} />
      ) : (
        // A new filter or scope starts on the first page; a state filter that names Done shows Done.
        <WorkTable key={`${JSON.stringify(filters)}:${myWork.scope}`} items={filteredItems} hasIntakes={hasIntakes}
          onOpenItem={detail.openItem} workflows={workflows} selectedId={detail.selectedItemId}
          showDoneDefault={Boolean(filters.workState)} gap={gap} onEmptyAction={onEmptyAction} />
      )}
    </div>
  );
}

function writebackPage(installed: Parameters<typeof hasConnector>[0]) {
  return providerWork.find((pack) => pack.key === writeback?.key && pack.Writeback && hasConnector(installed, pack.key))?.Writeback;
}

function WorkspaceFlows({ projects, workspaceId, nav }: Pick<WorkAreaPartProps, "projects" | "workspaceId" | "nav">) {
  const locale = useLocale();
  const teams = projects.filter((project) => !project.private && project.is_active !== false);
  if (workspaceId && teams.some((project) => project.id === workspaceId)) {
    return <WorkFlowsPage key={workspaceId} workspaceId={workspaceId} reloadKey={nav.reloadToken} />;
  }
  return <>
    <p>{text(locale, "Flows need a team workspace.", "Flows benötigen einen Team-Workspace.")}</p>
    <ChooseWorkspaceLine projects={teams} locale={locale} />
  </>;
}

function WorkAreaContentGrid({ nav, view, projects, workspaceId, workspaceName, onOpenAdminTab }: WorkAreaPartProps) {
  const Writeback = writebackPage(nav.installed);
  const { activeNav, setActiveNav, plansTab, setPlansTab, reloadToken, refreshAll, openWorkspaceSettings } = nav;
  const locale = useLocale();
  const openWorkItems = () => setActiveNav("board");
  const { items, workflows, refresh } = nav.data;
  const { myWork, askMyWork, detail, detailRevision, setDetailRevision, selectedItem, location, asPage, settled, ready, showItems } = view;
  // Epics stays on screen while the items reload, so a changed item reloads its progress explicitly.
  const progressKey = `${reloadToken}:${detailRevision}`;
  return (
<div className="work-area__content-grid" hidden={asPage || undefined}>
  <div className="work-area__content-main">
    {ready && activeNav === "board" && askMyWork ? <WorkMyWorkPanel myWork={myWork} items={items} /> : null}
    {showItems ? <WorkItemsPanel nav={nav} view={view} /> : null}
    {activeNav === "changePlans" ? (
      <WorkPlansPage tab={plansTab} onTab={setPlansTab} projectId={workspaceId} onOpenWorkItems={openWorkItems}
        onRefresh={refreshAll} reloadKey={`${reloadToken}:${detail.planRevision}`} selectedPlanId={detail.selectedPlanId}
        onOpenPlan={detail.openPlan} onOpenApprovalRule={() => onOpenAdminTab?.("approvalRule")} />
    ) : null}
    {activeNav === "runs" ? (
      <WorkRunsPage projectId={workspaceId} reloadKey={reloadToken} onRefresh={refreshAll} onOpenWorkItems={openWorkItems} />
    ) : null}
    {activeNav === "flows" ? <WorkspaceFlows projects={projects} workspaceId={workspaceId} nav={nav} /> : null}
    {ready && activeNav === "epics" ? (
      <>
        <WorkEpicsPage items={items} reloadKey={progressKey} onOpenItem={detail.openItem} workspaceId={workspaceId}
          onOpenIntake={() => setActiveNav("intake")} />
        {workspaceId ? <WorkspaceOutcomeSection workspaceId={workspaceId} reloadKey={progressKey} /> : null}
        {workspaceId ? <WorkspaceTrendsSection workspaceId={workspaceId} reloadKey={progressKey} /> : null}
      </>
    ) : null}
    {activeNav === "intake" ? (
      workspaceId ? (
        <WorkIntakePage key={workspaceId} workspaceId={workspaceId} workspaceName={workspaceName} reloadKey={reloadToken}
          onOpenConnectors={() => openWorkspaceSettings("connectors")} />
      ) : <ChooseWorkspaceLine projects={projects} locale={locale} purpose={text(locale, "to see its intake", "um seine Eingänge zu sehen")} />
    ) : null}
    {activeNav === "writeback" && !Writeback ? <InstalledConnectorsNotice installed={nav.installed} blocked /> : null}
    {settled && activeNav === "writeback" && writeback && Writeback ? (
      workspaceId ? <Writeback workflows={workflows} workspaceId={workspaceId} projects={projects} onChanged={refresh} />
        : <ChooseWorkspaceLine projects={projects} locale={locale}
          purpose={text(locale, writeback.choose.en, writeback.choose.de)} />
    ) : null}
  </div>
  {selectedItem && !asPage ? (
    <WorkItemDetailPanel item={selectedItem} workflows={workflows} onClose={detail.close}
      pageHref={workItemPageHref(location.search, location.pathname)}
      projects={projects} onItemChanged={() => { setDetailRevision((value) => value + 1); void refresh(); }}
      focusPlanId={detail.selectedPlanId} onSelectPlan={detail.selectPlanVersion} onPlansChanged={detail.markPlansChanged} />
  ) : detail.selectedItemId ? (
    <WorkItemDetailPending selection={detail.selection} onClose={detail.close} />
  ) : null}
</div>
  );
}
