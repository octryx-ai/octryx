// The state of the code map workbench: the repository scope, the shown view, the inspection and how a review moves it.
import { useEffect, useId, useLayoutEffect, useMemo, useRef, useState, type RefObject } from "react";

import type { WholeChange } from "../changes/reviewScope";
import type { GraphRepository, WorkspaceSummary } from "./api";
import { originInScope, selectionLimit } from "./codeMapModel";
import type { SearchKind } from "./CodeMapScope";
import { pointStart, type ReviewPoint } from "./codeMapStarts";
import { repositoryLabels } from "./repositoryNames";
import type { MapImpact } from "./systemMapImpact";
import { useWorkspaceImpact, type ImpactStart, type ImpactState } from "./useCodeMap";
import { useWholeChange } from "./useWholeChange";

const ANALYZED = ["ready", "partial", "truncated"];

/** `changed` is the shown diff. The impact covers only the current inspection, so neither is derived from the other. */
function mapImpact(state: ImpactState, changed?: ReadonlySet<string>): MapImpact | undefined {
  if (state.phase === "idle") return changed ? { changed } : undefined;
  const inspection = { changed, label: state.start.label };
  if (state.phase === "loading") return { ...inspection, pending: true };
  return state.phase === "ready" && ANALYZED.includes(state.impact.status)
    ? { ...inspection, impact: state.impact } : { ...inspection, unavailable: true };
}

function useCodeMapSelection(repositories: GraphRepository[], point: ReviewPoint | null) {
  const labels = useMemo(() => repositoryLabels(repositories), [repositories]);
  const [selected, setSelected] = useState(() => repositories.map((item) => item.id));
  const [originId, setOriginId] = useState(() => originInScope(repositories, selected, point?.repositoryId ?? ""));
  const [kind, setKind] = useState<SearchKind>(point ? "path" : "symbol");
  const [term, setTerm] = useState(point?.path ?? "");
  return { labels, selected, setSelected, originId, setOriginId, kind, setKind, term, setTerm };
}

function useCodeMapView({ workspaceId, summary, selected, whole, openMap }: {
  workspaceId: string; summary: WorkspaceSummary; selected: string[]; whole?: WholeChange; openMap?: boolean;
}) {
  const [system, setSystem] = useState(Boolean(openMap));
  const [visited, setVisited] = useState(Boolean(openMap));
  const canMap = selected.length > 0 && selected.length <= selectionLimit(summary);
  const [pickerOpen, setPickerOpen] = useState(!canMap);
  const [wholeWanted, setWholeWanted] = useState(true);
  const { impact: wholeImpact, retry: retryWhole } = useWholeChange({
    workspaceId, selected, repositories: summary.repositories, whole, enabled: visited && canMap,
  });
  const shownWhole = wholeWanted ? wholeImpact : null;
  return { system, setSystem, visited, setVisited, canMap, pickerOpen, setPickerOpen, wholeWanted, setWholeWanted, shownWhole, retryWhole };
}

function useMapOverlay(state: ImpactState, shownWhole: MapImpact | null, changed?: ReadonlySet<string>, incompleteDiff?: boolean) {
  return useMemo(() => {
    const current = shownWhole ? { ...shownWhole, changed } : mapImpact(state, changed);
    return incompleteDiff ? { ...current, incompleteDiff: true } : current;
  }, [state, changed, incompleteDiff, shownWhole]);
}

/** Set the returned flag before leaving the system map to move the focus to the inspection. */
function useInspectionFocus(system: boolean, resultRef: RefObject<HTMLDivElement | null>) {
  const focusInspection = useRef(false);
  useLayoutEffect(() => {
    if (!system && focusInspection.current) {
      focusInspection.current = false;
      resultRef.current?.focus();
    }
  }, [system, resultRef]);
  return focusInspection;
}

function useInitialInspection(start: ImpactStart | null, inspect: (start: ImpactStart) => void) {
  const initial = useRef(start);
  useEffect(() => {
    if (initial.current) inspect(initial.current);
  }, [inspect]);
}

type Selection = ReturnType<typeof useCodeMapSelection>;
type View = ReturnType<typeof useCodeMapView>;
type Inspection = ReturnType<typeof useWorkspaceImpact>;

// Selecting another file in the same review must not reset the map, its repository scope or the batch read.
function useReviewedPoint(point: ReviewPoint | null, repositories: GraphRepository[],
  { selected, setKind, setOriginId, setTerm }: Selection, { canMap, system, wholeWanted }: View, { inspect, clear }: Inspection) {
  const pointKey = JSON.stringify(point);
  const previousPoint = useRef(pointKey);
  useLayoutEffect(() => {
    if (previousPoint.current === pointKey) return;
    previousPoint.current = pointKey;
    clear();
    setKind("path");
    setOriginId(originInScope(repositories, selected, point?.repositoryId ?? ""));
    const available = point && selected.includes(point.repositoryId);
    setTerm(available ? point.path : "");
    if (available && canMap && (!system || !wholeWanted)) inspect(pointStart(point, selected));
  }, [pointKey, point, selected, repositories, canMap, system, wholeWanted, inspect, clear, setKind, setOriginId, setTerm]);
}

export type CodeMapWorkbenchInput = {
  workspaceId: string;
  summary: WorkspaceSummary;
  point: ReviewPoint | null;
  changed?: ReadonlySet<string>;
  incompleteDiff?: boolean;
  whole?: WholeChange;
  openMap?: boolean;
};

export function useCodeMapWorkbench({ workspaceId, summary, point, changed, incompleteDiff, whole, openMap }: CodeMapWorkbenchInput) {
  const { repositories } = summary;
  const selection = useCodeMapSelection(repositories, point);
  const { selected } = selection;
  const inspection = useWorkspaceImpact(workspaceId);
  const resultRef = useRef<HTMLDivElement>(null);
  const view = useCodeMapView({ workspaceId, summary, selected, whole, openMap });
  const overlay = useMapOverlay(inspection.state, view.shownWhole, changed, incompleteDiff);
  const toolbarId = useId();
  const focusInspection = useInspectionFocus(view.system, resultRef);
  const startsAtPoint = !openMap && point && selected.length <= selectionLimit(summary);
  useInitialInspection(startsAtPoint ? pointStart(point, selected) : null, inspection.inspect);
  useReviewedPoint(point, repositories, selection, view, inspection);
  return { selection, inspection, resultRef, view, overlay, toolbarId, focusInspection };
}

export type CodeMapWorkbenchState = ReturnType<typeof useCodeMapWorkbench>;
