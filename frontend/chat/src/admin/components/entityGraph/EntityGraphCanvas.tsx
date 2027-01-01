// The graph's stage. Desktop: the canvas fills the stage, the legend sits on it, the selected entity's details
// dock on the right (the graph stays visible and dims everything outside the neighbourhood), and the ranked
// entity list opens on the left as the accessible reading path. Phone (narrow stage): the ranked list first; a
// selection shows that entity's focused neighbourhood above its details. Escape closes the details and returns
// focus to the entity.

import { lazy, Suspense, useCallback, useEffect, useMemo, useRef, useState, type ReactNode, type RefObject } from "react";
import { text, useLocale } from "../../../i18n/index";
import type { EntityGraphEdge, EntityGraphNode, EntityNodeDetail } from "./entityGraphTypes";
import type { MatchBasis } from "./entityGraphMatches";
import type { ClusterBox, Placed } from "./kgLayout";
import { egoLayout } from "./kgLayout";
import { preloadGraphCanvas } from "./kgCanvasLoader";
import { slotColor } from "./kgView";
import { rankEntities } from "./entityGraphReading";
import { AdminEntityGraphDetailPanel } from "./AdminEntityGraphDetailPanel";
import { EntityGraphEntityList } from "./EntityGraphEntityList";
import "./entity-graph-reader.css";

const KnowledgeGraphCanvas = lazy(preloadGraphCanvas);

// Below this stage width the phone reading applies (list first, focused neighbourhood on selection).
export const NARROW_STAGE_PX = 640;

type Props = {
  workspaceId: string;
  nodes: EntityGraphNode[]; edges: EntityGraphEdge[]; positions: Map<string, Placed>; slots: Map<string, number>;
  selectedId: string; neighborIds: Set<string>; matches: Set<string>; bases: Map<string, MatchBasis>;
  query: string; searching: boolean;
  detail: EntityNodeDetail | null; detailLoading: boolean;
  listOpen?: boolean;
  // The entity the whole view is centred on, if any.
  focusNodeId?: string;
  // Display names of structure groups, when they differ from the group's key.
  typeNames?: Map<string, string>;
  // Entities an Expand just added (highlighted for a moment); Expand itself adds to the view.
  freshIds?: Set<string>;
  viewKey?: string;
  clusters?: ClusterBox[];
  labelPool?: Set<string>;
  fitIds?: string[];
  faintIds?: Set<string>;
  onExpand?: (id: string) => void;
  legend?: ReactNode;
  onSelect: (id: string) => void; onFocus: (id: string) => void; onClose: () => void;
  onSearchFor?: (name: string) => void;
};

/** The stage's width once measured (0 before, and where nothing can be measured). */
function useWidth(ref: RefObject<HTMLElement | null>): number {
  const [width, setWidth] = useState(0);
  useEffect(() => {
    const element = ref.current;
    if (!element || typeof ResizeObserver === "undefined") return;
    const observer = new ResizeObserver(() => setWidth(element.clientWidth));
    observer.observe(element);
    return () => observer.disconnect();
  }, [ref]);
  return width;
}

// Closing the details returns to the entity: its list item, else its circle, else the canvas (the circle may not be drawn).
function returnFocusTo(stage: HTMLElement | null, id: string) {
  const shown = (selector: string) =>
    Array.from(stage?.querySelectorAll<HTMLElement>(selector) ?? []).filter((item) => item.offsetParent);
  const target = shown("[data-entity-id]").find((item) => item.dataset.entityId === id)
    ?? shown(".react-flow__node").find((item) => item.dataset.id === id) ?? shown(".kg-canvas")[0];
  target?.focus({ preventScroll: true });
}

/** Closes the details and, once the selection is gone, returns the focus to the entity they were about. */
function useCloseDetails(stage: RefObject<HTMLElement | null>, selectedId: string, onClose: () => void): () => void {
  const returnFocus = useRef("");
  const close = useCallback(() => {
    returnFocus.current = selectedId;
    onClose();
  }, [selectedId, onClose]);

  useEffect(() => {
    const id = returnFocus.current;
    if (selectedId || !id) return;
    returnFocus.current = "";
    returnFocusTo(stage.current, id);
  }, [selectedId, stage]);

  return close;
}

type EgoInput = Pick<Props, "selectedId" | "nodes" | "edges" | "neighborIds"> & { narrow: boolean };

/** The phone's picture: the selected entity and its neighbours only. */
function useEgoGraph({ narrow, selectedId, nodes, edges, neighborIds }: EgoInput) {
  return useMemo(() => {
    if (!narrow || !selectedId) return null;
    const centre = nodes.find((node) => node.id === selectedId);
    if (!centre) return null;
    const around = nodes.filter((node) => node.id !== selectedId && neighborIds.has(node.id));
    const ids = new Set([selectedId, ...around.map((node) => node.id)]);
    return {
      nodes: [centre, ...around], positions: egoLayout(centre, around),
      edges: edges.filter((edge) => ids.has(edge.source) && ids.has(edge.target) && (edge.source === selectedId || edge.target === selectedId)),
    };
  }, [narrow, selectedId, nodes, edges, neighborIds]);
}

export function EntityGraphCanvas(props: Props) {
  const { nodes, edges, positions, slots, selectedId, neighborIds, matches, onSelect, onFocus, onClose } = props;
  const locale = useLocale();
  const ranked = useMemo(() => rankEntities(nodes, edges, matches, locale), [nodes, edges, matches, locale]);
  const mentionIds = useMemo(() => new Set(nodes.filter((node) => node.layer === "evidence").map((node) => node.id)), [nodes]);
  const viewIds = useMemo(() => new Set(nodes.map((node) => node.id)), [nodes]);
  const stage = useRef<HTMLDivElement | null>(null);
  const width = useWidth(stage);
  const narrow = width > 0 && width < NARROW_STAGE_PX;
  const close = useCloseDetails(stage, selectedId, onClose);
  const ego = useEgoGraph({ narrow, selectedId, nodes, edges, neighborIds });

  const waiting = <p className="kg-stage__wait" role="status">{text(locale, "Drawing the graph…", "Graph wird gezeichnet…")}</p>;
  const canvas = (mode: "full" | "ego") => <Suspense fallback={waiting}>
    <KnowledgeGraphCanvas mode={mode} ranked={ranked} nodes={mode === "ego" && ego ? ego.nodes : nodes}
      edges={mode === "ego" && ego ? ego.edges : edges} positions={mode === "ego" && ego ? ego.positions : positions}
      slots={slots} selectedId={selectedId} matches={matches} fresh={props.freshIds} viewKey={mode === "full" ? props.viewKey : undefined}
      clusters={mode === "full" ? props.clusters : undefined} labelPool={mode === "full" ? props.labelPool : undefined}
      fitIds={mode === "full" ? props.fitIds : undefined} faintIds={mode === "full" ? props.faintIds : undefined} typeNames={props.typeNames} onSelect={onSelect}
      onExpand={props.onExpand ?? onFocus} onClear={close} />
  </Suspense>;
  const listShown = narrow ? !selectedId : Boolean(props.listOpen);
  const typeOf = props.detail?.node_type ?? nodes.find((node) => node.id === selectedId)?.node_type ?? "";

  return <div ref={stage} className="kg-stage" data-narrow={narrow || undefined} data-list={listShown || undefined}
    data-detail={selectedId ? true : undefined}
    onKeyDown={(event) => { if (event.key === "Escape" && selectedId) { event.preventDefault(); close(); } }}>
    {narrow && !selectedId ? props.legend : null}
    <aside className="kg-stage__list" hidden={!listShown}>
      <EntityGraphEntityList ranked={ranked} bases={props.bases} query={props.query} selectedId={selectedId}
        mentionIds={mentionIds} neighborIds={neighborIds} searching={props.searching} onSelect={onSelect} />
    </aside>
    {narrow
      ? (ego ? <div className="kg-stage__ego">{canvas("ego")}</div> : null)
      : <div className="kg-stage__canvas">
        {width > 0 ? canvas("full") : null}
        {props.legend}
      </div>}
    {selectedId ? <AdminEntityGraphDetailPanel workspaceId={props.workspaceId} entityId={selectedId} focusNodeId={props.focusNodeId}
      entityName={nodes.find((node) => node.id === selectedId)?.display_name ?? ""} detail={props.detail} loading={props.detailLoading}
      typeColor={slotColor(slots.get(typeOf))}
      viewEdges={edges} viewIds={viewIds} onSelect={onSelect} onFocusNode={onFocus} onExpand={props.onExpand} onBack={close}
      onSearchFor={props.onSearchFor} /> : null}
  </div>;
}
