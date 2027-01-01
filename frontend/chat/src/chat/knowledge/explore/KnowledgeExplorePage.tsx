import { text, useLocale } from "../../../i18n/index";
import { useCallback, useState } from "react";
import type { ProjectOption } from "../../../chatOptionTypes";
import { AdminEntityGraphViews as EntityGraphSlot } from "../../../features/knowledge/AdminEntityGraphViews";
import { useAdminNavigation } from "../../../features/navigation/adminNavigation";
import type { AdminTab } from "../../../features/governance/adminPanelTypes.governance";
import { keepWorkspaceInUrl } from "../../../features/knowledge/knowledgeNavigation";
import { KnowledgeRelationshipsPanel } from "../KnowledgeRelationshipsPanel";
import { SegmentedTabs } from "../../../layout/SegmentedTabs";
import { ExploreEntityPanel } from "./ExploreEntityPanel";
import { ExploreFilterBar } from "./ExploreFilterBar";
import {
  EXPLORE_TABS, EXPLORE_VIEW_LABELS, entityPageHref, exploreViews, searchForHref, type ExploreFilter, type ExploreView,
} from "./exploreModel";
import { useEntitySelection, useExploreFilter, useExploreState, writeExploreAddress, type ExplorePageState } from "./useExploreState";
import "./knowledge-explore.css";

type Props = {
  workspaceId: string;
  view: ExploreView;
  isAdmin: boolean;
  mayAuthor?: boolean;
  projects: ProjectOption[];
  onWorkspaceChange: (workspaceId: string) => void;
};

// The ways out of the current view: the other view, the graph centred on the entity, and the document search.
function useExploreNavigation(workspaceId: string, view: ExploreView, { state, setState, replacedTerm }: ExplorePageState,
  openAdminTab: (tab: AdminTab) => void) {
  const open = useCallback((tab: AdminTab) => { keepWorkspaceInUrl(workspaceId); openAdminTab(tab); }, [workspaceId, openAdminTab]);
  const switchTo = (next: ExploreView) => {
    if (next === view) return;
    // The type means something else in the other view (kind of relationship vs. entity type), so it is reset.
    const replaced = next === "list" ? replacedTerm.current : null;
    const text = replaced && state.text === replaced.entity ? replaced.text : state.text;
    if (next === "list") replacedTerm.current = null;
    setState((previous) => { const kept = { ...previous, type: "", text }; writeExploreAddress(kept); return kept; });
    open(EXPLORE_TABS[next]);
  };
  // "Show in graph" hands the entity over as the term: the search field shows what the graph looks for, and the
  // graph still centres on the exact entity.
  const showInGraph = () => {
    setState((previous) => { const kept = { ...previous, type: "", text: previous.entity }; writeExploreAddress(kept); return kept; });
    replacedTerm.current = { entity: state.entity, text: state.text };
    open(EXPLORE_TABS.graph);
  };
  const searchFor = useCallback((name: string) => {
    if (typeof window !== "undefined") {
      window.history.replaceState(window.history.state, "", searchForHref(window.location.href, name));
    }
    open("knowledgeLibrary");
  }, [open]);
  return { open, switchTo, showInGraph, searchFor };
}

type EntitySelection = ReturnType<typeof useEntitySelection>;
type ExploreNavigation = ReturnType<typeof useExploreNavigation>;

// Knowledge → Explore: who is connected to what, and what changed. One page with two
// views as segments, List (a compact table of relationships) and Graph (admins), one filter bar and one selected
// entity for both; the entity opens in the side panel over the dimmed list, or as a page. The view is the page id
// (`knowledgeRelationships` or `knowledgeGraph`); filter, entity and "as page" live in the address.
export function KnowledgeExplorePage({ workspaceId, view: requested, isAdmin, mayAuthor, projects, onWorkspaceChange }: Props) {
  const locale = useLocale();
  const { openAdminTab } = useAdminNavigation();
  const views = exploreViews(isAdmin);
  const view: ExploreView = views.includes(requested) ? requested : "list";
  const explore = useExploreState();
  const { state, update, busy } = explore;
  const { typeOptions, origins, filter } = useExploreFilter(view, explore, locale);
  const selection = useEntitySelection(explore);
  const navigation = useExploreNavigation(workspaceId, view, explore, openAdminTab);
  const { switchTo, searchFor } = navigation;
  // Without any extracted relationship the list shows only its notice: a filter could not find anything.
  const [nothingExtracted, setNothingExtracted] = useState(false);
  const showFilter = view === "graph" || !nothingExtracted;

  return (
    <div className="knowledge-explore">
      <div className="knowledge-explore__bar">
        {views.length > 1 ? <SegmentedTabs label={text(locale, "Explore view", "Ansicht")} idPrefix="explore-view" value={view}
          tabs={views.map((entry) => ({ key: entry, label: text(locale, EXPLORE_VIEW_LABELS[entry], entry === "list" ? "Liste" : "Graph") }))}
          onChange={(next) => switchTo(next as ExploreView)} testId="explore-views" /> : null}
        {showFilter ? <ExploreFilterBar filter={filter} typeLabel={view === "graph" ? text(locale, "Entity type", "Entitätstyp") : text(locale, "Kind of relationship", "Beziehungsart")}
          typeOptions={typeOptions} originOptions={origins} busy={busy} showType={view !== "graph"}
          onChange={(next) => update({ ...next, entity: next.text !== state.text ? "" : state.entity })} /> : null}
      </div>
      {view === "graph" ? (
        <EntityGraphSlot projectId={workspaceId} setProjectId={onWorkspaceChange} projects={projects}
          query={filter.text} onlyType={filter.type} selectName={state.entity} onSelectedName={selection.pickEntity}
          onTypes={explore.setNodeTypes} onSearchFor={searchFor} onShowList={() => switchTo("list")} />
      ) : (
        <ExploreList workspaceId={workspaceId} isAdmin={isAdmin} mayAuthor={mayAuthor} filter={filter} canShowGraph={views.includes("graph")}
          explore={explore} selection={selection} navigation={navigation} onNothingExtracted={setNothingExtracted} />
      )}
    </div>
  );
}

function ExploreList({ workspaceId, isAdmin, mayAuthor, filter, canShowGraph, explore, selection, navigation, onNothingExtracted }:
  Pick<Props, "workspaceId" | "isAdmin" | "mayAuthor"> & {
    onNothingExtracted: (nothing: boolean) => void;
    filter: ExploreFilter; canShowGraph: boolean; explore: ExplorePageState; selection: EntitySelection; navigation: ExploreNavigation;
  }) {
  const { state, update, facts, setFacts, busy, setBusy, trail, asPage } = explore;
  const { pickEntity, followEntity, previousEntity } = selection;
  const { open, searchFor, showInGraph } = navigation;
  return (
    <div className="knowledge-explore__list">
      {/* As a page the list stays mounted but hidden: it loads the relationships the entity shows. */}
      <div hidden={Boolean(state.entity && asPage)}>
        <KnowledgeRelationshipsPanel canManageSources={Boolean(mayAuthor || isAdmin)} canManageChanges={isAdmin} workspaceId={workspaceId} filter={filter} entity={state.entity}
          onSelectEntity={pickEntity} onFacts={setFacts} onBusy={setBusy} onOpen={open} onNothingExtracted={onNothingExtracted}
          onResetFilter={() => update({ text: "", type: "", origin: "" })} />
      </div>
      {/* Keyed, so following an entity moves focus into its sheet again. */}
      {state.entity ? <ExploreEntityPanel key={state.entity} entity={state.entity} facts={facts} busy={busy}
        canShowGraph={canShowGraph} mode={asPage ? "page" : "panel"} previous={trail[trail.length - 1]}
        onBack={previousEntity} onFindRelationships={(name) => update({ text: name, type: "", origin: "" })}
        pageHref={typeof window === "undefined" ? undefined : entityPageHref(window.location.href, state.entity)}
        onSearchFor={searchFor} onShowInGraph={showInGraph} onSelectEntity={followEntity}
        onClose={() => pickEntity("")} /> : null}
    </div>
  );
}
