// Current workspace GraphDB explorer: source-authorized relationships as a graph a person can read. A top bar
// with the count of what is visible, the focus trail and Advanced; the clustered canvas (kgLayout) with the legend as the
// type filter; the selected entity's details docked beside it; the ranked entity list as the accessible path;
// and inspectable evidence for every link.

import { SourceMap } from "./SourceMap";
import { FIRST_SOURCE_PAGE, type SourceRequest } from "./sourceMapRequest";
import { useEffect, useMemo, useState } from "react";
import { text, useLocale } from "../../../i18n/index";
import { countLine, onlyType as soloType, sourceCount, toggleType } from "./kgView";
import { groupNames, groupsNote } from "./kgCommunities";
import { matchCountLine } from "./entityGraphMatches";
import { expandNoteText } from "./expandNote";
import { EntityGraphKindFilter } from "./EntityGraphKindFilter";
import { SourcePages, SourceViewSwitch } from "./EntityGraphSources";
import { EntityGraphStatus, IncompleteNote } from "./EntityGraphStatus";
import { GRAPH_LAYERS, graphNotice, incompleteNote, typeLegend } from "./entityGraphPresentation";
import { GraphSchema } from "./GraphSchema";
import { EntityGraphLayerFilter } from "./EntityGraphLayerFilter";
import { EntityGraphCanvas } from "./EntityGraphCanvas";
import { EntityGraphFocusBar } from "./EntityGraphFocusBar";
import { EntityGraphMatchPages } from "./EntityGraphMatchPages";
import { EntityGraphLegend } from "./EntityGraphLegend";
import { EntityGraphRelationships } from "./EntityGraphRelationships";
import { EntityGraphToolbar } from "./EntityGraphToolbar";
import { nodeNamed, ONLY_NOISE_NOTE, ONLY_NOISE_NOTE_DE } from "./entityGraphNoise";
import { useEntityGraphLayout, useEntityGraphLegend, useEntityGraphVisibility } from "./useEntityGraphView";
import { useEntityGraphExpand } from "./useEntityGraphExpand";
import {
  useEntityGraphDetail, useEntityGraphFocus, useEntityGraphLoad, useEntityGraphState, type EntityGraphState,
} from "./useEntityGraphPanelState";
import "./knowledge-graph.css";

type Props = {
  projectId: string;
  // Knowledge → Explore drives the graph from its shared filter bar: the term (then the graph's own
  // search field is hidden), one entity type, the entity selected in the other view, and "Search for this".
  query?: string;
  onlyType?: string;
  selectName?: string;
  onSelectedName?: (name: string) => void;
  onTypes?: (nodeTypes: Record<string, number> | undefined) => void;
  onSearchFor?: (name: string) => void;
  // The other Explore view, offered when the graph cannot be read.
  onShowList?: () => void;
};

// A loaded graph centres on the entity "Show in graph" named, reopens the entity selected before, and reports its types.
function useEntityGraphReopen(g: EntityGraphState, selectName: string, openDetail: (nodeId: string) => Promise<void>,
  onTypes?: (nodeTypes: Record<string, number> | undefined) => void) {
  const { payload, centring, reopenId, setActiveQuery, setQuery, setFocusName, setFocusNodeId } = g;
  useEffect(() => {
    const name = centring.current;
    if (!payload || !name) return;
    centring.current = "";
    const centre = nodeNamed(payload.nodes, name);
    if (!centre) return;
    setActiveQuery(""); setQuery(""); setFocusName(centre.display_name); setFocusNodeId(centre.id);
    reopenId.current = centre.id;
  }, [payload, centring, reopenId, setActiveQuery, setQuery, setFocusName, setFocusNodeId]);

  useEffect(() => {
    if (!payload || centring.current) return;
    // The entity selected before (Back, or the other Explore view) opens again when this view shows it.
    const named = selectName.trim().toLowerCase();
    const wanted = reopenId.current
      || (named ? payload.nodes.find((node) => node.display_name.trim().toLowerCase() === named)?.id ?? "" : "");
    reopenId.current = "";
    if (wanted && payload.nodes.some((node) => node.id === wanted)) void openDetail(wanted);
    // Only a new payload reopens; a selection made here is already open.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [payload, openDetail]);

  useEffect(() => { onTypes?.(payload?.state === "ok" ? payload.stats?.node_types : undefined); }, [payload, onTypes]);
}

// What the view shows: layout, visible entities and links, Expand, the legend, the notice and the count line.
function useEntityGraphViewModel(g: EntityGraphState, projectId: string, onlyType: string, nameOf: (nodeId: string) => string) {
  const { payload, additions, showNoise, focusNodeId, hiddenTypes, hiddenKinds, selectedId, layers, requestEpoch, noteTimer,
    setExpandNote, setAdditions, setFreshIds, setError, activeQuery, loading } = g;
  const locale = useLocale();
  const layout = useEntityGraphLayout({ payload, additions, showNoise, focusNodeId, onlyType, hiddenTypes });
  const { grouping, positions, loadedNodes, loadedEdges } = layout;
  const visibility = useEntityGraphVisibility({
    payload, additions, grouping, loadedNodes, loadedEdges, hiddenTypes, hiddenKinds, selectedId });
  const { slots, visibleNodes, visibleIds, visibleEdges } = visibility;

  // Expand adds what is new around an entity to this view; it never replaces the view. The ids the view
  // shows go along (over the server's limit: the selection, the entity, its neighbours and the hubs first).
  const expandNode = useEntityGraphExpand({ projectId, payload, additions, positions, selectedId, layers, nameOf,
    requestEpoch, noteTimer, setExpandNote, setAdditions, setFreshIds, setError });

  // Groups: the catch-all groups go last in the legend, whatever their size.
  // The loosely connected ring: fitted around, not into; its lines drawn faint.
  const legendView = useEntityGraphLegend({ payload, grouping, loadedNodes, visibleNodes,
    visibleIds, hiddenTypes, slots, activeQuery });
  const { legend, bases } = legendView;
  const allTypes = legend.map((item) => item.type);
  const typeInfo = typeLegend(payload?.stats?.node_types, locale);
  const typeNote = grouping ? groupsNote(layout.baseNodes[0]?.node_type, locale) : typeInfo?.kind === "note" ? typeInfo.text : undefined;
  const typeNames = useMemo(() => groupNames(grouping, locale), [grouping, locale]);
  const notice = graphNotice(payload, visibleNodes.length, activeQuery, focusNodeId, locale);
  const reading = Boolean(payload && !notice && !loading);
  const graphCount = loadedNodes.some(node => node.layer !== "evidence") ? countLine({
    entities: visibleNodes.filter(node => node.layer !== "evidence").length,
    relationships: visibleEdges.filter(edge => edge.layer !== "evidence").length }, locale) : "";
  // Grouping replaces node_type with the group's name, so sources are recognised by the types the server sent.
  const sourceIds = new Set((payload?.nodes ?? []).concat(additions.nodes)
    .filter(node => node.layer === "evidence" && node.node_type === "Source").map(node => node.id));
  const mentionCount = loadedNodes.some(node => sourceIds.has(node.id))
    ? sourceCount(visibleNodes.filter(node => sourceIds.has(node.id)).length, locale) : "";
  const total = payload?.stats?.matching_sources ?? 0;
  const matchCount = !total && activeQuery.trim() ? matchCountLine(bases.size, activeQuery, locale) : "";
  const count = payload?.state === "ok" ? [graphCount, mentionCount, matchCount].filter(Boolean).join(" · ") : null;
  const limited = Boolean(payload?.truncated) || total > sourceIds.size;
  return { ...layout, ...visibility, ...legendView, expandNode, allTypes, typeNote, typeNames, notice, reading, count, limited };
}

type EntityGraphViewModel = ReturnType<typeof useEntityGraphViewModel>;

// The clustered canvas with its legend and the selected entity's details.
function EntityGraphReader({ g, view, projectId, openDetail, focusOn, closeDetail, onSearchFor }: {
  g: EntityGraphState;
  view: EntityGraphViewModel;
  projectId: string;
  openDetail: (nodeId: string) => Promise<void>;
  focusOn: (nodeId: string) => void;
  closeDetail: () => void;
  onSearchFor?: (name: string) => void;
}) {
  const { selectedId, activeQuery, detail, detailLoading, listOpen, freshIds, setHiddenTypes } = g;
  const { visibleNodes, visibleEdges, positions, slots, neighborIds, matches, bases, viewKey, clusterLabels, grouping, fitIds,
    ringIds, expandNode, legend, allTypes, typeNote, typeNames } = view;
  return (
    <EntityGraphCanvas workspaceId={projectId} nodes={visibleNodes} edges={visibleEdges}
      positions={positions} slots={slots} selectedId={selectedId} neighborIds={neighborIds} matches={matches} bases={bases}
      query={activeQuery} searching={Boolean(activeQuery)} detail={selectedId ? detail : null} detailLoading={detailLoading}
      listOpen={listOpen} freshIds={freshIds} viewKey={viewKey} clusters={clusterLabels} labelPool={grouping?.hubs}
      fitIds={fitIds} focusNodeId={g.focusNodeId} typeNames={typeNames}
      faintIds={ringIds.size ? ringIds : undefined} onExpand={(id) => void expandNode(id)}
      legend={<EntityGraphLegend items={legend} onToggle={(type) => setHiddenTypes((previous) => toggleType(previous, type))}
        onOnly={(type) => setHiddenTypes((previous) => soloType(previous, type, allTypes))}
        onShowAll={() => setHiddenTypes(new Set())} note={typeNote} names={typeNames} kind={grouping ? "groups" : "types"} />}
      onSelect={(id) => void openDetail(id)} onFocus={focusOn} onClose={closeDetail} onSearchFor={onSearchFor} />
  );
}

// A source node opened from the schema widens the layers; the way back restores them with the view it left.
function useSchemaInspect(g: EntityGraphState, focusOn: (nodeId: string) => void, goBack: (index: number) => void) {
  const inspect = (id: string) => {
    g.setLayers(GRAPH_LAYERS.map((layer) => layer.id));
    focusOn(id);
  };
  return { inspect, leave: goBack };
}

export function AdminEntityGraphPanel({ projectId, query: sharedQuery, onlyType = "", selectName = "", onSelectedName,
  onTypes, onSearchFor, onShowList }: Props) {
  const locale = useLocale();
  const g = useEntityGraphState(sharedQuery, selectName);
  const { payload, loading, error, query, setQuery, activeQuery, setActiveQuery, focusNodeId, setFocusNodeId, focusName,
    setFocusName, trail, setTrail, setHiddenTypes, hiddenKinds, setHiddenKinds, maxNodes, setMaxNodes, listOpen, setListOpen,
    showNoise, setShowNoise, layers, setLayers, selectedId, expandNote } = g;
  const loadGraph = useEntityGraphLoad(g, projectId, sharedQuery);
  const { openDetail, closeDetail } = useEntityGraphDetail(g, projectId, onSelectedName);
  const { nameOf, focusOn, goBack } = useEntityGraphFocus(g);
  const schema = useSchemaInspect(g, focusOn, goBack);
  useEntityGraphReopen(g, selectName, openDetail, onTypes);
  const view = useEntityGraphViewModel(g, projectId, onlyType, nameOf);
  const { noiseOnly, kinds, visibleNodes, visibleEdges, notice, reading, count, limited } = view;
  const clearContext = () => { setQuery(""); setActiveQuery(""); setFocusNodeId(""); setFocusName(""); setTrail([]); };
  // Back to the defaults: no search or focus, every type and relationship kind shown, structure nodes by the default.
  const reset = () => { clearContext(); setHiddenTypes(new Set()); setHiddenKinds(new Set()); setShowNoise(false); };
  const current = { query: activeQuery, focusNodeId, focusName, selectedId };
  const [mode, setMode] = useState({ key: "", map: false });
  const key = JSON.stringify([projectId, activeQuery]);
  const [source, setSource] = useState<{ key: string; request: SourceRequest }>();
  const hits = payload?.stats?.matching_sources ?? 0;
  const canMap = Boolean(payload?.state === "ok" && !loading && activeQuery.trim() && hits && !focusNodeId && !onlyType
    && layers.length === GRAPH_LAYERS.length && !g.sourcePage);
  const map = canMap && (mode.key === key ? mode.map : !payload?.nodes.some(node => node.layer !== "evidence" && node.matched));
  return (
    <div className="entity-graph kg">
      <GraphSchema projectId={projectId} query={(activeQuery || focusName || nameOf(focusNodeId)).trim()}
        onFocus={schema.inspect} depth={trail.length} onReturn={schema.leave} />
      {canMap && <SourceViewSwitch hits={hits} activeQuery={activeQuery} map={map} onChange={map => setMode({ key, map })} />}
      {(!map || sharedQuery === undefined) && <EntityGraphToolbar query={query} onQueryChange={setQuery}
        onSearch={() => { setFocusNodeId(""); setFocusName(""); setTrail([]); setActiveQuery(query.trim()); }}
        canReset={Boolean(activeQuery || focusNodeId)} onReset={clearContext}
        maxNodes={maxNodes} onMaxNodes={setMaxNodes} showNoise={showNoise} onShowNoise={setShowNoise}
        count={map ? null : count} note={expandNoteText(expandNote, locale) || (noiseOnly ? text(locale, ONLY_NOISE_NOTE, ONLY_NOISE_NOTE_DE) : "")}
        truncated={limited} listOpen={listOpen} onListOpen={reading ? setListOpen : undefined}
        kinds={kinds.length > 1 ? <EntityGraphKindFilter kinds={kinds} hidden={hiddenKinds}
          onToggle={(kind) => setHiddenKinds((previous) => toggleType(previous, kind))} /> : undefined}
        layers={<EntityGraphLayerFilter selected={layers} onChange={setLayers} counts={payload?.stats?.layers} />}
        trail={<EntityGraphFocusBar current={current} trail={trail} onBack={goBack} />}
        showSearch={sharedQuery === undefined} />}
      <IncompleteNote note={incompleteNote(payload, locale)} onRetry={() => void loadGraph()} />
      <EntityGraphMatchPages payload={payload} page={g.matchPage} loading={loading} onPage={g.setMatchPage} />
      {map && <div><SourceMap key={key} projectId={projectId} query={activeQuery.trim()}
        request={source?.key === key ? source.request : FIRST_SOURCE_PAGE}
        setRequest={request => setSource({ key, request })} /></div>}
      {!map && <>
      <SourcePages g={g} canMap={canMap} />
      <EntityGraphStatus error={error} loading={loading} notice={notice} onShowList={onShowList} payloadState={payload?.state || ""} projectId={projectId}
        onRetry={() => void loadGraph()} onReset={reset} detailError={g.detailError} onRetryDetail={() => void openDetail(selectedId)} />
      {reading ? <EntityGraphReader g={g} view={view} projectId={projectId} openDetail={openDetail} focusOn={focusOn}
        closeDetail={closeDetail} onSearchFor={onSearchFor} /> : null}
      {reading && payload?.state === "ok" ? <EntityGraphRelationships
        payload={{ ...payload, nodes: visibleNodes, edges: visibleEdges }} onSelect={(id) => void openDetail(id)} /> : null}
      </>}
    </div>
  );
}
