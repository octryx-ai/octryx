// The graph explorer's state hooks: the request, the view's search, focus and filters; loading the graph; the
// selected entity's details; and focusing on an entity with a trail back.
import { useCallback, useEffect, useRef, useState } from "react";
import { readJson } from "../../../features/format/adminPanelHelpers";
import { preloadGraphCanvas } from "./kgCanvasLoader";
import type { EntityGraphPayload, EntityNodeDetail, GraphLayer } from "./entityGraphTypes";
import { acceptsGraphPayload, GRAPH_LAYERS, graphExplorerUrl } from "./entityGraphPresentation";
import { GRAPH_ERRORS } from "./entityGraphErrors";
import { startGraphLoad, type GraphLoad } from "./entityGraphRequest";
import type { ExpandNote } from "./expandNote";
import { cutTrail, pushContext, type GraphContext } from "./entityGraphFocusTrail";
import type { GraphAdditions } from "./useEntityGraphView";

// The API's largest window; the clustered canvas reads it, so the graph opens with it.
const DEFAULT_MAX_NODES = 150;
export const NO_ADDITIONS: GraphAdditions = { nodes: [], edges: [], positions: new Map() };

export function useEntityGraphState(sharedQuery: string | undefined, selectName: string) {
  const requestEpoch = useRef(0);
  // "Show in graph" for an entity: the graph first searches its name, then centres on the exact match
  // (its neighbourhood) instead of showing the general top entities.
  // "Show in graph" also puts the name into the shared search field; a term that is that very name still centres.
  const centring = useRef(!sharedQuery || sharedQuery.trim().toLowerCase() === selectName.trim().toLowerCase()
    ? selectName.trim() : "");
  const detailEpoch = useRef(0);
  const [payload, setPayload] = useState<EntityGraphPayload | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [query, setQuery] = useState(sharedQuery ?? "");
  const [activeQuery, setActiveQuery] = useState(sharedQuery || centring.current);
  const [focusNodeId, setFocusNodeId] = useState("");
  const [focusName, setFocusName] = useState("");
  const [trail, setTrail] = useState<GraphContext[]>([]);
  // The entity to reopen once a restored context has loaded (Back keeps the reader where it was).
  const reopenId = useRef("");
  const [hiddenTypes, setHiddenTypes] = useState<Set<string>>(new Set());
  const [hiddenKinds, setHiddenKinds] = useState<Set<string>>(new Set());
  const [maxNodes, setMaxNodes] = useState(DEFAULT_MAX_NODES);
  const [layers, setLayers] = useState<GraphLayer[]>(GRAPH_LAYERS.map((layer) => layer.id));
  const [page, setPage] = useState({ key: "", number: 0, of: "sources" });
  const pageKey = JSON.stringify([activeQuery, focusNodeId, maxNodes, layers]);
  // One view pages through sources or through matching entities, never both.
  const pageOf = (of: string) => (page.key === pageKey && page.of === of ? page.number : 0);
  const sourcePage = pageOf("sources");
  const matchPage = pageOf("entities");
  const setSourcePage = (number: number) => setPage({ key: pageKey, number, of: "sources" });
  const setMatchPage = (number: number) => setPage({ key: pageKey, number, of: "entities" });
  const [listOpen, setListOpen] = useState(false);
  const [showNoise, setShowNoise] = useState(false);
  const [selectedId, setSelectedId] = useState("");
  const [detail, setDetail] = useState<EntityNodeDetail | null>(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const [detailError, setDetailError] = useState("");
  // Additive Expand: entities and relationships added to this view, with their own positions.
  const [additions, setAdditions] = useState<GraphAdditions>(NO_ADDITIONS);
  const [freshIds, setFreshIds] = useState<Set<string>>(new Set());
  const [expandNote, setExpandNote] = useState<ExpandNote | null>(null);
  const noteTimer = useRef(0);
  useEffect(() => () => window.clearTimeout(noteTimer.current), []);

  // Fetch the drawing code while the graph is requested, not after it arrived (see kgCanvasLoader).
  useEffect(() => {
    if (typeof window !== "undefined" && typeof window.ResizeObserver === "function") void preloadGraphCanvas?.();
  }, []);
  return {
    requestEpoch, centring, detailEpoch, payload, setPayload, loading, setLoading, error, setError, query, setQuery, activeQuery,
    setActiveQuery, focusNodeId, setFocusNodeId, focusName, setFocusName, trail, setTrail, reopenId, hiddenTypes, setHiddenTypes,
    hiddenKinds, setHiddenKinds, maxNodes, setMaxNodes, listOpen, setListOpen, showNoise, setShowNoise, layers, setLayers,
    selectedId, setSelectedId, detail, setDetail, detailLoading, setDetailLoading, additions, setAdditions, freshIds, setFreshIds,
    detailError, setDetailError, expandNote, setExpandNote, noteTimer, sourcePage, setSourcePage, matchPage, setMatchPage,
  };
}

export type EntityGraphState = ReturnType<typeof useEntityGraphState>;

// A new shared search term starts over: no focus, no trail, and the graph asks for that term.
function useSharedGraphQuery(g: EntityGraphState, sharedQuery: string | undefined) {
  const { centring, setFocusNodeId, setFocusName, setTrail, setQuery, setActiveQuery } = g;
  useEffect(() => {
    if (sharedQuery === undefined) return;
    setFocusNodeId(""); setFocusName(""); setTrail([]);
    setQuery(sharedQuery); setActiveQuery(sharedQuery || centring.current);
  }, [sharedQuery, centring, setFocusNodeId, setFocusName, setTrail, setQuery, setActiveQuery]);
}

// Loads the graph for the current search, focus, window and layers; a newer request cancels the one before it.
export function useEntityGraphLoad(g: EntityGraphState, projectId: string, sharedQuery: string | undefined) {
  const { requestEpoch, detailEpoch, activeQuery, focusNodeId, maxNodes, layers, setSelectedId, setDetail,
    setDetailLoading, setPayload, setAdditions, setFreshIds, setExpandNote, setLoading, setError } = g;
  const { sourcePage, matchPage, setDetailError } = g;
  const running = useRef<GraphLoad<EntityGraphPayload> | null>(null);
  // By value: an equal selection in a new array is the same request.
  const layerKey = layers.join(",");
  const loadGraph = useCallback(async () => {
    // Changed inputs cancel the running load (the effect below), so one still running asks for this very view.
    if (running.current) return;
    const epoch = ++requestEpoch.current;
    ++detailEpoch.current;
    setSelectedId("");
    setDetail(null);
    setDetailLoading(false);
    setDetailError("");
    setPayload(null);
    setAdditions(NO_ADDITIONS);
    setFreshIds(new Set());
    setExpandNote(null);
    setLoading(true);
    setError("");
    try {
      const selected = layerKey.split(",").filter(Boolean) as GraphLayer[];
      const load = startGraphLoad<EntityGraphPayload>(
        graphExplorerUrl(projectId, activeQuery, focusNodeId, maxNodes, selected)
          + (sourcePage ? `&source_page=${sourcePage}` : "")
          + (matchPage ? `&match_page=${matchPage}` : ""));
      running.current = load;
      const data = await load.answer;
      if (epoch !== requestEpoch.current) return;
      if (!acceptsGraphPayload(data, projectId)) throw new Error(GRAPH_ERRORS.workspace);
      setPayload(data);
    } catch (err) {
      if (epoch === requestEpoch.current) setError(err instanceof Error ? err.message : GRAPH_ERRORS.load);
    } finally {
      if (epoch === requestEpoch.current) { running.current = null; setLoading(false); }
    }
  }, [projectId, activeQuery, focusNodeId, maxNodes, layerKey, sourcePage, matchPage, requestEpoch, detailEpoch, setSelectedId, setDetail, setDetailLoading,
    setDetailError, setPayload, setAdditions, setFreshIds, setExpandNote, setLoading, setError]);

  useSharedGraphQuery(g, sharedQuery);

  useEffect(() => {
    const requests = requestEpoch;
    const details = detailEpoch;
    void loadGraph();
    return () => {
      ++requests.current;
      ++details.current;
      running.current?.cancel();
      running.current = null;
    };
  }, [loadGraph, requestEpoch, detailEpoch]);
  return loadGraph;
}

// Opens and closes the selected entity's details.
export function useEntityGraphDetail(g: EntityGraphState, projectId: string, onSelectedName?: (name: string) => void) {
  const { detailEpoch, setSelectedId, setDetail, setDetailLoading, setDetailError } = g;
  const openDetail = useCallback(async (nodeId: string) => {
    const epoch = ++detailEpoch.current;
    setSelectedId(nodeId);
    setDetail(null);
    setDetailLoading(true);
    setDetailError("");
    try {
      const data = await readJson<EntityNodeDetail>(
        `/api/v1/workspaces/${encodeURIComponent(projectId)}/knowledge/graph/explorer/nodes/${encodeURIComponent(nodeId)}`,
      );
      if (epoch !== detailEpoch.current) return;
      if (data.state !== "ok" || data.workspace_id !== projectId) throw new Error(GRAPH_ERRORS.details);
      setDetail(data);
      onSelectedName?.(data.display_name);
    } catch (err) {
      if (epoch === detailEpoch.current) setDetailError(err instanceof Error ? err.message : GRAPH_ERRORS.detailsLoad);
    } finally {
      if (epoch === detailEpoch.current) setDetailLoading(false);
    }
  }, [projectId, onSelectedName, detailEpoch, setSelectedId, setDetail, setDetailLoading, setDetailError]);

  const closeDetail = useCallback(() => {
    ++detailEpoch.current;
    setSelectedId("");
    setDetail(null);
    setDetailLoading(false);
    setDetailError("");
    onSelectedName?.("");
  }, [onSelectedName, detailEpoch, setSelectedId, setDetail, setDetailLoading, setDetailError]);
  return { openDetail, closeDetail };
}

// An entity's name, focusing the view on an entity, and going back along the focus trail.
export function useEntityGraphFocus(g: EntityGraphState) {
  const { payload, additions, detail, activeQuery, focusNodeId, focusName, selectedId, trail, reopenId, setTrail, setActiveQuery,
    setQuery, setFocusName, setFocusNodeId } = g;
  const { layers, setLayers } = g;
  const nameOf = useCallback((nodeId: string) =>
    payload?.nodes.find((node) => node.id === nodeId)?.display_name
    || additions.nodes.find((node) => node.id === nodeId)?.display_name
    || (detail?.id === nodeId ? detail.display_name : "")
    || detail?.relations.find((relation) => relation.peer_id === nodeId)?.peer_name || "", [payload, additions, detail]);

  const focusOn = useCallback(
    (nodeId: string) => {
      setTrail((previous) => pushContext(previous, { layers, query: activeQuery, focusNodeId, focusName, selectedId }));
      setActiveQuery("");
      setQuery("");
      setFocusName(nameOf(nodeId));
      setFocusNodeId(nodeId);
      reopenId.current = nodeId;
    },
    [layers, activeQuery, focusNodeId, focusName, selectedId, nameOf, reopenId, setTrail, setActiveQuery, setQuery, setFocusName, setFocusNodeId],
  );

  const goBack = (index: number) => {
    const step = cutTrail(trail, index);
    if (!step) return;
    setTrail(step.trail);
    if (step.previous.layers) setLayers(step.previous.layers);
    setActiveQuery(step.previous.query);
    setQuery(step.previous.query);
    setFocusNodeId(step.previous.focusNodeId);
    setFocusName(step.previous.focusName);
    reopenId.current = step.previous.selectedId;
  };
  return { nameOf, focusOn, goBack };
}
