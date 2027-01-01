// The state of the system map: the width of its canvas, the place it shows and the search for another place.
import { useEffect, useLayoutEffect, useMemo, useRef, useState, type KeyboardEvent, type RefObject } from "react";
import { columnsFor } from "./systemMapLayout";
import { fileKey, homeOf, searchPlaces, type Place, type SystemGraph, type SystemModel } from "./systemMapModel";
import { pageOf } from "./systemMapScene";

/** `picked` is a card or a line. A new `target` moves the viewport, a new choice on the map does not. */
type Spot = { scope: string; page: number; picked: string | null; target: { id: string | null } };
type View = Spot & { graph: SystemGraph; selectedId?: string };

function spotOf(model: SystemModel, target: Place): Spot {
  if (target.kind !== "file") return { scope: target.id, page: 0, picked: null, target: { id: null } };
  const scope = target.parent ?? model.root;
  return { scope: scope.id, page: pageOf(scope, target), picked: target.id, target: { id: target.id } };
}

/** The view after new data or a new choice of the host; the place on the map stays when it still exists. */
function enter(model: SystemModel, graph: SystemGraph, selectedId?: string, before?: View): View {
  const selected = selectedId === undefined ? undefined : model.places.get(fileKey(selectedId));
  const kept = before && model.places.has(before.scope) ? before : null;
  const news = !kept || (kept.selectedId !== selectedId && kept.picked !== selected?.id);
  const spot = selected && news ? spotOf(model, selected) : kept ?? spotOf(model, homeOf(model));
  return { ...spot, graph, selectedId };
}

/** How many columns of cards fit into the canvas. */
export function useCanvasColumns() {
  const canvas = useRef<HTMLDivElement>(null);
  const [columns, setColumns] = useState(4);
  useLayoutEffect(() => {
    const element = canvas.current;
    if (!element || typeof ResizeObserver === "undefined") return;
    const measure = () => { if (element.clientWidth) setColumns(columnsFor(element.clientWidth)); };
    const observer = new ResizeObserver(measure);
    measure();
    observer.observe(element);
    return () => observer.disconnect();
  }, []);
  return { canvas, columns };
}

/** The place on the map with the ways to another one, and the headings that take the focus after a move. */
export function useSystemMapView(model: SystemModel, graph: SystemGraph, selectedId?: string) {
  const heading = useRef<HTMLHeadingElement>(null);
  const details = useRef<HTMLHeadingElement>(null);
  const focusNext = useRef<RefObject<HTMLHeadingElement> | null>(null);
  const [stored, setStored] = useState(() => enter(model, graph, selectedId));
  let view = stored;
  if (stored.graph !== graph || stored.selectedId !== selectedId) {
    view = enter(model, graph, selectedId, stored);
    setStored(view);
  }
  const { page, picked, target } = view;

  // The control that was used may be gone after a move, so the focus continues at the matching heading.
  useEffect(() => {
    focusNext.current?.current?.focus();
    focusNext.current = null;
  }, [view]);

  const move = (spot: Partial<Spot>, next: RefObject<HTMLHeadingElement> | null) => {
    focusNext.current = next;
    setStored((value) => ({ ...value, ...spot }));
  };
  return {
    scope: model.places.get(view.scope) ?? model.root, page, picked, target, heading, details,
    show: (next: Place) => move(spotOf(model, next), heading),
    turn: (next: number) => move({ page: next, picked: null, target: { id: null } }, heading),
    pick: (id: string) => move({ picked: id === picked ? null : id }, null),
    pickInDetails: (id: string | null) => move({ picked: id }, details),
  };
}

export function useSystemMapSearch(model: SystemModel) {
  const [query, setQuery] = useState("");
  const [searching, setSearching] = useState(false);
  const field = useRef<HTMLInputElement>(null);
  const toggle = useRef<HTMLButtonElement>(null);
  const results = useMemo(() => searchPlaces(model, query), [model, query]);
  useEffect(() => { if (searching) field.current?.focus(); }, [searching]);
  const close = () => { setQuery(""); setSearching(false); };
  const onKeyDown = (event: KeyboardEvent) => {
    if (event.key !== "Escape") return;
    event.preventDefault();
    event.stopPropagation();
    close();
    toggle.current?.focus();
  };
  const onToggle = () => { if (searching) close(); else setSearching(true); };
  return { query, setQuery, searching, field, toggle, results, close, onKeyDown, onToggle };
}

export type SystemMapView = ReturnType<typeof useSystemMapView>;
export type SystemMapSearch = ReturnType<typeof useSystemMapSearch>;
