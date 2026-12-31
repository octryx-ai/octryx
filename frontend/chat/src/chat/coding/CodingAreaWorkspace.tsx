import { useEffect } from "react";

import { CodingSessionDetail } from "./CodingSessionDetail";
import type { ProjectOption } from "../../chatOptionTypes";
import type { AdminTab } from "../../features/governance/adminPanelTypes.governance";
import { useActiveWorkspace } from "../../features/workspace/useActiveWorkspace";
import { requestWorkspaceSettings } from "../../features/projectsTab/workspaceSettingsLink";
import { CodingSessionStartDialog } from "./CodingSessionStartDialog";
import { CODING_NAV_ITEMS, codingViewParam, type CodingNavKey } from "./codingNav";
import { text, useLocale } from "../../i18n/index";
import { replacePageAddress } from "../../areaTabEvent";
import { codingPurposeText, workEntryText, workGroupText } from "../work/workNavText";
import { workAreaGroup, workAreaLabel } from "../work/workAreaMenu";
import { CodingSessionList, CodingSummary } from "./CodingSessionQueue";
import { CodingNoFacetMatch, CodingSessionFacets, CodingSessionsError } from "./CodingSessionFacets";
import { NO_SESSION_FACETS } from "./codingSessionFilters";
import { sessionsText } from "./codingSessionsGerman";
import { WORK_INTAKE_HREF } from "./codingQueuePresenter";
import { CodingMissingSessionNotice } from "./CodingQueueEmptyState";
import { CodingExecutionNotice } from "./CodingExecutionNotice";
import { PageHeader } from "../../layout/PageHeader";
import { LoadingState } from "../../layout/LoadingState";
import { replaceCodingWorkItemUrl, storeSidebarCollapsedPreference } from "./codingAreaBrowser";
import { useCodingAreaState } from "./useCodingAreaState";
import { useCodingAreaSessions, type CodingAreaState } from "./useCodingAreaSessions";
import { RESTART_REASON, startCodingAgent } from "./codingAgentStart";
import { CodingAreaSidebar } from "./CodingAreaSidebar";
import { CodingConfigurePages } from "./CodingConfigurePages";
import { CodingAreaEmptyQueue, CodingAreaStartAction, CodingSessionFilters } from "./CodingAreaQueueParts";
import { CodingAgentWork } from "./workOverview/CodingAgentWork";

type CodingAreaWorkspaceProps = {
  openEngineering?: () => void;
  projects?: ProjectOption[];
  initialWorkspaceId?: string | null;
  onOpenAdminTab?: (tab: AdminTab) => void;
};

type SessionsPaneProps = {
  state: CodingAreaState;
  lists: ReturnType<typeof useCodingAreaSessions>;
  onStartAgent: (restart: boolean) => void;
};

// The session list beside the selected session's detail (or the notice for an item without a session).
function CodingSessionsPane({ state, lists, onStartAgent }: SessionsPaneProps) {
  const { selectedId, setSelectedId, setActiveTab, refreshReview, setStartDialogOpen } = state;
  const { filteredSessions, selectedSession, selectedWorkItem } = lists;
  return (
    <div className={`coding-area__layout ${selectedSession ? "has-detail" : ""}`}>
      <CodingSessionList
        sessions={filteredSessions}
        selectedId={selectedId}
        onSelect={(id) => {
          setSelectedId(id);
          replaceCodingWorkItemUrl(id);
          setActiveTab("overview");
        }}
      />
      {selectedSession ? (
        <CodingSessionDetail
          session={selectedSession}
          detail={lists.shownDetail}
          loading={state.detailLoading}
          activeTab={state.activeTab}
          startingAgent={state.agentStartBusy}
          reviewMemory={state.reviewMemory}
          onTabChange={setActiveTab}
          onStartAgent={() => onStartAgent(false)}
          onRestartAgent={() => onStartAgent(true)}
          onReviewRecorded={() => void refreshReview(selectedSession.id)}
          onRetryReview={() => void refreshReview(selectedSession.id)}
          onRetryDetail={() => state.setDetailReload((count) => count + 1)}
        />
      ) : selectedWorkItem ? (
        <CodingMissingSessionNotice workItem={selectedWorkItem} onStart={() => setStartDialogOpen(true)} />
      ) : null}
    </div>
  );
}

// The chosen page stays in the address, as Work's pages do: a reload reopens it and its page help is its own.
function useCodingViewAddress(activeNav: CodingNavKey) {
  useEffect(() => {
    try {
      const url = new URL(window.location.href);
      if (url.searchParams.get("coding_view") === codingViewParam(activeNav)) return;
      url.searchParams.set("coding_view", codingViewParam(activeNav));
      replacePageAddress(url.toString());
    } catch {
      // An address that cannot be written leaves the page as it is.
    }
  }, [activeNav]);
}

function CodingAreaBody({ state, lists, activeQueue, workspaceId, workspaceName, activeNavItem,
  onOpenAdminTab, openWorkspaceSettings, onStartAgent }: SessionsPaneProps & {
  activeQueue: ReturnType<typeof useCodingAreaState>["sessionQueue"] | null;
  workspaceId: string;
  workspaceName: string;
  activeNavItem: (typeof CODING_NAV_ITEMS)[number];
  onOpenAdminTab?: (tab: AdminTab) => void;
  openWorkspaceSettings: (section: "connectors" | "repositories" | "access" | "coding") => void;
}) {
  const { sessions, loading, error, executionNotice, search, setSearch, setSessionQueue, setActiveNav, refresh } = state;
  const locale = useLocale();
  const { queueSessions, filteredSessions, keepDetail, facets } = lists;
  const unread = Boolean(error) && sessions.length === 0;
  const narrowed = queueSessions.length > 0 && Boolean(facets.phase || facets.repository);
  const showEmpty = !loading && !unread && filteredSessions.length === 0;
  return (
    <div className="work-area__body">
      {activeQueue ? (
        <CodingSessionFilters sessions={sessions} sessionQueue={state.sessionQueue} setSessionQueue={setSessionQueue}
          showSearch={queueSessions.length > 0} search={search} setSearch={setSearch} />
      ) : null}
      {activeQueue ? <CodingSessionFacets sessions={sessions} facets={facets} onChange={state.setFacets} /> : null}
      {activeQueue && !loading ? <CodingSummary sessions={sessions} /> : null}
      {error ? <CodingSessionsError error={error} onRetry={unread && activeQueue ? () => void refresh() : null} /> : null}
      {executionNotice ? <CodingExecutionNotice notice={executionNotice} /> : null}
      {/* Only on the Sessions pages that list them (on Work › Repositories these skeleton rows
          stood next to the repository list's own loading and empty state). */}
      {loading && activeQueue ? <LoadingState label={sessionsText(locale, "coding sessions")} onRetry={() => void refresh()} /> : null}
      <CodingConfigurePages activeQueue={activeQueue} workspaceId={workspaceId} workspaceName={workspaceName}
        activeNav={state.activeNav} activeNavItem={activeNavItem} onOpenAdminTab={onOpenAdminTab}
        openWorkspaceSettings={openWorkspaceSettings} setActiveNav={setActiveNav} addingRule={state.addingRule}
        setAddingRule={state.setAddingRule} setRulesEditable={state.setRulesEditable} />
      {activeQueue && showEmpty && narrowed ? (
        <CodingNoFacetMatch onClear={() => { state.setFacets(NO_SESSION_FACETS); setSearch(""); }} />
      ) : null}
      {activeQueue && showEmpty && !narrowed ? (
        <CodingAreaEmptyQueue queue={activeQueue} queueCount={queueSessions.length} workItemCount={state.workItemCount}
          search={search} sessions={sessions} onStart={() => state.setStartDialogOpen(true)}
          onClearSearch={() => setSearch("")} onOpenQueue={setSessionQueue} />
      ) : null}
      {!loading && activeQueue && (filteredSessions.length > 0 || keepDetail) ? (
        <CodingAgentWork state={state} lists={lists}>
          <CodingSessionsPane state={state} lists={lists} onStartAgent={onStartAgent} />
        </CodingAgentWork>
      ) : null}
    </div>
  );
}

// The page's handlers: Workspace settings, the sidebar toggle and the coding agent's start or restart.
function codingAreaActions(
  state: CodingAreaState,
  selectedSession: ReturnType<typeof useCodingAreaSessions>["selectedSession"],
  workspaceId: string,
  onOpenAdminTab?: (tab: AdminTab) => void,
) {
  // Workspace settings → a section of the active Workspace (Connectors, Repositories, Access).
  function openWorkspaceSettings(section: "connectors" | "repositories" | "access" | "coding") {
    if (workspaceId) requestWorkspaceSettings(workspaceId, section);
    onOpenAdminTab?.("projects");
  }

  function toggleSidebarCollapsed() {
    state.setSidebarCollapsed((current) => {
      const next = !current;
      storeSidebarCollapsedPreference(next);
      return next;
    });
  }

  const onStartAgent = (restart: boolean) =>
    void startCodingAgent(state, selectedSession, restart
      ? { restartFromScratch: true, restartReason: RESTART_REASON }
      : { restartFromScratch: false });
  return { openWorkspaceSettings, toggleSidebarCollapsed, onStartAgent };
}

export function CodingAreaWorkspace({ projects = [], initialWorkspaceId = null, onOpenAdminTab, openEngineering }: CodingAreaWorkspaceProps = {}) {
  const locale = useLocale();
  const [workspaceId] = useActiveWorkspace(projects, initialWorkspaceId);
  const workspaceName = projects.find((project) => project.id === workspaceId)?.name ?? "";
  const state = useCodingAreaState(workspaceId);
  const { sessionQueue, workItemCount, loading, activeNav, setActiveNav, sidebarCollapsed,
    rulesEditable, setStartDialogOpen, refresh } = state;

  const activeQueue = activeNav === "sessions" ? sessionQueue : null;
  useCodingViewAddress(activeNav);
  const lists = useCodingAreaSessions(state, activeQueue);
  const activeNavItem = CODING_NAV_ITEMS.find((item) => item.key === activeNav) || CODING_NAV_ITEMS[0];
  const routeLabel = workAreaLabel("coding", activeNav);
  const title = workEntryText(locale, { host: "coding", key: activeNav, label: routeLabel === activeNav ? activeNavItem.label : routeLabel });
  // Why a coding session cannot start yet, or null when it can.
  const noItems = !loading && workItemCount === 0;
  const startBlocked = !workspaceId ? "Select a Workspace first" : !noItems ? null
    : state.error ? "Work items could not be loaded" : "Import work items first";

  const { openWorkspaceSettings, toggleSidebarCollapsed, onStartAgent } =
    codingAreaActions(state, lists.selectedSession, workspaceId, onOpenAdminTab);

  return (
    <main className={`work-area coding-area ${sidebarCollapsed ? "work-area--sidebar-collapsed" : ""}`}>
      <CodingAreaSidebar sidebarCollapsed={sidebarCollapsed} toggleSidebarCollapsed={toggleSidebarCollapsed}
        activeNav={activeNav} setActiveNav={setActiveNav} openEngineering={openEngineering} />

      <section className="work-area__main">
        {/* A page outside the menu (the Delivery pipeline, opened from Coding rules) keeps its own name, not its key. */}
        <PageHeader eyebrow={`Coding · ${workGroupText(locale, workAreaGroup("coding", activeNav) || "Configure")}`}
          title={title} purpose={codingPurposeText(locale, activeNavItem)}
          secondary={activeQueue ? <button type="button" className="work-area__button" onClick={() => void refresh()}
            aria-label={text(locale, "Refresh", "Aktualisieren")} title={text(locale, "Refresh", "Aktualisieren")}>
            <svg width="16" height="16" viewBox="0 0 20 20" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="1.6">
              <path d="M17 8a7 7 0 1 0-.6 5M17 3v5h-5" />
            </svg>
          </button> : null}
          primary={<CodingAreaStartAction rulesPage={activeNav === "rules"} canAddRule={Boolean(rulesEditable && workspaceId)}
            activeQueue={activeQueue} startBlocked={startBlocked}
            startBlockedHref={workspaceId && noItems && !state.error ? WORK_INTAKE_HREF : undefined} onAddRule={() => state.setAddingRule(true)}
            onStart={() => setStartDialogOpen(true)} />} />

        <CodingAreaBody state={state} lists={lists} activeQueue={activeQueue} workspaceId={workspaceId}
          workspaceName={workspaceName} activeNavItem={activeNavItem}
          onOpenAdminTab={onOpenAdminTab} openWorkspaceSettings={openWorkspaceSettings} onStartAgent={onStartAgent} />
      </section>
      <CodingSessionStartDialog
        open={state.startDialogOpen}
        items={state.workItems}
        repositoryProfiles={state.repositoryProfiles}
        onClose={() => setStartDialogOpen(false)}
        onCreated={(workItemId) => {
          setStartDialogOpen(false);
          void refresh(workItemId);
        }}
      />
    </main>
  );
}
