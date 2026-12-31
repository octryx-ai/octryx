import { writeback } from "../../providers/workNavigation";
// State of the Work area: the data, the page in the address (nav, items mode, plans tab, plugin page), filters,
// the sidebar preference, and the filtered items with the selected item's detail.
import { useEffect, useMemo, useState, type Dispatch, type SetStateAction } from "react";
import { visibleToReader } from "./workAccess";
import { useWorkAreaData } from "./useWorkAreaData";
import { workFilterOptions } from "./workFilterOptions";
import { assigneeFilterOptions } from "./workPeople";
import { readSidebarCollapsedPreference, storeSidebarCollapsedPreference } from "./workSidebarPreference";
import type { WorkFilters as WorkFiltersValue, WorkNavKey } from "./workTypes";
import type { WorkItem } from "./workItemTypes";
import { filterWorkItems } from "./workUtils";
import { useWorkFilters } from "./workFilterMemory";
import { useWorkReturn } from "./workReturn";
import { workListGap, type WorkEmptyAction } from "./workEmptyStates";
import type { AdminTab } from "../../features/governance/adminPanelTypes.governance";
import { useWorkDetailSelection } from "./useWorkDetailSelection";
import { useFullWorkItem } from "./useFullWorkItem";
import { isWorkItemPage } from "./workDetailLink";
import { workLocation, writeWorkView, type WorkItemsMode, type WorkPlansTab } from "./workNavRedirects";
import { requestWorkspaceSettings } from "../../features/projectsTab/workspaceSettingsLink";
import { useMyWork } from "./myWork/useMyWork";
import { itemsInScope, needsChoice, openingScope } from "./myWork/myWorkModel";
import { lacksConnector } from "../../features/connectors/connectorPresence";
import { useInstalledConnectors } from "../../features/connectors/installedConnectors";
import { usePluginSlots } from "../../features/plugins/usePluginSlots";
import { desktopFetch } from "../../features/plugins/pluginUiApi";
import { pagesOfArea } from "../../features/plugins/pluginUiModel";
import { readPluginPage, writePluginPage } from "./workNavRedirects";

// Plans and Intake load their own data.
const SELF_LOADING = new Set<WorkNavKey>(["runs", "changePlans", "intake"]);

// A plugin's page in the Work menu (plugins contract §4), kept in the address as `plugin_page=<install>:<page>`.
function useWorkPluginPage(workspaceId: string) {
  const [pluginPage, setPluginPage] = useState<string | null>(() => readPluginPage(window.location.search));
  const pluginSlots = usePluginSlots(workspaceId, desktopFetch);
  const pluginGroups = useMemo(() => pagesOfArea(pluginSlots.entries, "work"), [pluginSlots.entries]);
  const pluginEntry = pluginGroups.flatMap((group) => group.pages).find((page) => page.key === pluginPage) ?? null;
  useEffect(() => writePluginPage(pluginPage), [pluginPage]);
  return { pluginPage, setPluginPage, pluginGroups, pluginEntry };
}

function toggleSidebarPreference(setSidebarCollapsed: Dispatch<SetStateAction<boolean>>) {
  setSidebarCollapsed((current) => {
    const next = !current;
    storeSidebarCollapsedPreference(next);
    return next;
  });
}

export function useWorkAreaNavigation(
  workspaceId: string,
  canManageWork: boolean,
  onOpenAdminTab: ((tab: AdminTab) => void) | undefined,
) {
  const data = useWorkAreaData(workspaceId, canManageWork);
  const { refresh } = data;
  // The address decides the first page: today's entries, the removed ones redirected (workNavRedirects.ts).
  const [initial] = useState(() => workLocation(window.location.search));
  const [requestedNav, setActiveNav] = useState<WorkNavKey>(initial.nav);
  // A reader sees Work items instead of a manager page, whether a link, an action or a lost role led there.
  const allowedNav: WorkNavKey = canManageWork || visibleToReader("work", requestedNav) ? requestedNav : "board";
  // The write-back page belongs to its provider: without it Work items show; until that is known the address stays.
  const installed = useInstalledConnectors(Boolean(writeback && allowedNav === "writeback"));
  const activeNav: WorkNavKey = allowedNav === "writeback" && (!writeback || lacksConnector(installed, writeback.key)) ? "board" : allowedNav;
  const [itemsMode, setItemsMode] = useState<WorkItemsMode>(initial.itemsMode);
  const [plansTab, setPlansTab] = useState<WorkPlansTab>(initial.plansTab);
  const [filters, setFilters] = useWorkFilters(workspaceId);
  const [reloadToken, setReloadToken] = useState(0);
  const [sidebarCollapsed, setSidebarCollapsed] = useState(readSidebarCollapsedPreference);
  const plugin = useWorkPluginPage(workspaceId);

  // The chosen page stays in the address: a remount of the area reopens it instead of falling back to Work items.
  useEffect(() => writeWorkView({ nav: activeNav, itemsMode, plansTab }), [activeNav, itemsMode, plansTab]);

  // Switching the Workspace switches every Work page.
  useEffect(() => {
    void refresh();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [workspaceId]);

  const toggleSidebarCollapsed = () => toggleSidebarPreference(setSidebarCollapsed);

  // The page's one refresh: the Work items, the problems line, the open item and the page's own list.
  const refreshAll = () => { setReloadToken((token) => token + 1); void refresh(); };

  // Workspace settings → a section of the active Workspace (Connectors, Repositories, Access).
  function openWorkspaceSettings(section: "connectors" | "repositories" | "access") {
    if (workspaceId) requestWorkspaceSettings(workspaceId, section);
    onOpenAdminTab?.("projects");
  }

  function handleEmptyAction(action: WorkEmptyAction) {
    if (action === "openConnectors") openWorkspaceSettings("connectors");
    else if (action === "openSyncSettings") setActiveNav("intake");
  }

  return {
    data, initial, installed, activeNav, setActiveNav, itemsMode, setItemsMode, plansTab, setPlansTab, filters, setFilters,
    reloadToken, refreshAll, sidebarCollapsed, plugin, toggleSidebarCollapsed, openWorkspaceSettings,
    handleEmptyAction,
  };
}

export function useWorkAreaItems(
  workspaceId: string,
  { items, loading, error }: { items: WorkItem[]; loading: boolean; error: string | null },
  { filters, reloadToken, activeNav, handleEmptyAction }: {
    filters: WorkFiltersValue; reloadToken: number; activeNav: WorkNavKey; handleEmptyAction: (action: WorkEmptyAction) => void;
  },
  workspacesKnown: boolean,
) {
  const saved = useMyWork(workspaceId);
  const myWork = { ...saved, scope: openingScope(saved.scope, saved.scopeChosen, saved.state, items) };
  const gap = workListGap(items, filters, myWork.scope);
  const onEmptyAction = (action: WorkEmptyAction) => (action === "showAllItems" ? myWork.setScope("all") : handleEmptyAction(action));
  const filteredItems = useMemo(() => itemsInScope(filterWorkItems(items, filters), myWork.scope, myWork.state),
    [items, filters, myWork.scope, myWork.state]);
  const askMyWork = needsChoice(myWork.scope, myWork.state, myWork.changing);
  const options = useMemo(() => workFilterOptions(items), [items]);
  const assigneeLabels = useMemo(() => assigneeFilterOptions(items).labels, [items]);
  const [detailRevision, setDetailRevision] = useState(0);
  const detail = useWorkDetailSelection(workspacesKnown ? workspaceId : null, items, reloadToken, detailRevision);
  useWorkReturn(workspaceId, detail.selectedItemId, detail.selectedPlanId);
  // Lean list rows: the detail reads the item itself (useFullWorkItem.ts), also when it is not in the loaded pages.
  const selectedItem = useFullWorkItem(detail.selectedItemId, detail.selection.item,
    items.some((entry) => entry.id === detail.selectedItemId), reloadToken + detailRevision);
  const selfLoading = SELF_LOADING.has(activeNav);
  // "Open as page": the same detail full width in place of the list (work_item_view=page).
  const location = typeof window === "undefined" ? { search: "", pathname: "/chat" } : window.location;
  const asPage = Boolean(selectedItem) && isWorkItemPage(location.search);
  const settled = !loading && !error;
  // A reload keeps the loaded items on screen, with their scroll position, folds and table page.
  const ready = settled || items.length > 0;
  const showItems = ready && activeNav === "board" && !askMyWork;
  return {
    myWork, filteredItems, askMyWork, options, assigneeLabels, detail, detailRevision, setDetailRevision, selectedItem,
    selfLoading, location, asPage, settled, ready, showItems, gap, onEmptyAction,
  };
}
