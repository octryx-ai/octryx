// The state both Explore views share: filter and entity (kept in the address), the loaded facts and types, and the
// way back from an entity.
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import type { Locale } from "../../../i18n/index";
import {
  entityPageHref, entityTypeOptions, isEntityPage, keepOfferedType, originOptions, readExploreState, relationTypeOptions,
  withExploreState, type ExploreFact, type ExploreFilter, type ExploreState, type ExploreView,
} from "./exploreModel";

const readState = (): ExploreState =>
  readExploreState(typeof window === "undefined" ? "" : window.location.search);

export function writeExploreAddress(state: ExploreState) {
  if (typeof window === "undefined") return;
  const next = withExploreState(window.location.href, state);
  if (next !== window.location.href) window.history.replaceState(window.history.state, "", next);
}

export function useExploreState() {
  const [state, setState] = useState<ExploreState>(readState);
  const [facts, setFacts] = useState<ExploreFact[]>([]);
  const [nodeTypes, setNodeTypes] = useState<Record<string, number> | undefined>(undefined);
  const [busy, setBusy] = useState(false);
  // Entities followed inside the panel, and the term "Show in graph" replaced: what the ways back restore.
  const [trail, setTrail] = useState<string[]>([]);
  const replacedTerm = useRef<{ entity: string; text: string } | null>(null);
  // "Open as page" for the selected entity: the same address with a flag; closing it goes back to the list.
  const [asPage, setAsPage] = useState(() => isEntityPage(typeof window === "undefined" ? "" : window.location.search));
  useEffect(() => { writeExploreAddress(state); }, [state]);
  const leavePage = useCallback(() => {
    setAsPage(false);
    if (typeof window !== "undefined") window.history.replaceState(window.history.state, "", entityPageHref(window.location.href, "", false));
  }, []);
  const update = (next: Partial<ExploreState>) => setState((previous) => ({ ...previous, ...next }));
  return { state, setState, update, facts, setFacts, nodeTypes, setNodeTypes, busy, setBusy, trail, setTrail, replacedTerm, asPage, leavePage };
}

export type ExplorePageState = ReturnType<typeof useExploreState>;

/** The options the filter bar offers in this view, and the filter that applies. */
export function useExploreFilter(view: ExploreView, { state, facts, nodeTypes }: ExplorePageState, locale: Locale) {
  const typeOptions = useMemo(
    () => (view === "graph" ? entityTypeOptions(nodeTypes) : relationTypeOptions(facts, state.type, locale)), [view, nodeTypes, facts, state.type, locale]);
  const origins = useMemo(() => (view === "list" ? originOptions(facts, state.origin, locale) : []), [view, facts, state.origin, locale]);
  const type = view === "graph" ? keepOfferedType(state.type, typeOptions) : state.type;
  const filter: ExploreFilter = { text: state.text, type, origin: state.origin };
  return { typeOptions, origins, filter };
}

/** Selecting an entity, following one from the panel, and the way back. */
export function useEntitySelection({ state, setState, trail, setTrail, leavePage }: ExplorePageState) {
  const selectEntity = useCallback((entity: string) => {
    if (!entity) leavePage();
    setState((previous) => (previous.entity === entity ? previous : { ...previous, entity }));
  }, [leavePage, setState]);
  const pickEntity = useCallback((entity: string) => { setTrail([]); selectEntity(entity); }, [selectEntity, setTrail]);
  const followEntity = (entity: string) => { setTrail([...trail, state.entity]); selectEntity(entity); };
  const previousEntity = () => { selectEntity(trail[trail.length - 1] ?? ""); setTrail(trail.slice(0, -1)); };
  return { pickEntity, followEntity, previousEntity };
}
