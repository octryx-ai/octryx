// What the controls of the code map workbench do, on the state of the current render.
import type { ImpactCandidate, ImpactNode, WorkspaceSummary } from "./api";
import { originInScope, selectionLimit } from "./codeMapModel";
import type { SearchKind } from "./CodeMapScope";
import { fileStart, isReviewedFile, nodeStart, pointStart, type ReviewPoint } from "./codeMapStarts";
import type { SystemFile } from "./systemMapModel";
import type { ImpactStart } from "./useCodeMap";
import type { CodeMapWorkbenchState } from "./useCodeMapWorkbench";

/** The view switch, the repository scope and the way from the system map to one file. */
export function mapViewActions(summary: WorkspaceSummary, point: ReviewPoint | null,
  { selection, inspection, view, focusInspection }: CodeMapWorkbenchState) {
  const { selected, setSelected, setOriginId, setKind, setTerm } = selection;
  const { state, inspect, clear } = inspection;
  const { system, setSystem, setVisited, canMap, setPickerOpen, setWholeWanted } = view;

  function inspectFile(file: SystemFile) {
    focusInspection.current = true;
    setSystem(false);
    setOriginId(file.repository);
    setKind("path");
    setTerm(file.path);
    // The reviewed file stays one step back, in the scope that is selected now.
    const trail = point && selected.includes(point.repositoryId) && !isReviewedFile(point, file.repository, file.revision, file.path)
      ? [pointStart(point, selected)] : [];
    inspect(fileStart(file, selected), trail);
  }

  function inspectCurrent() {
    if (state.phase === "idle" && point && canMap && selected.includes(point.repositoryId)) inspect(pointStart(point, selected));
  }

  function changeScope(next: string[]) {
    clear();
    setVisited(system);
    if (system) setPickerOpen(true);
    setSelected(next);
    setOriginId((current) => originInScope(summary.repositories, next, current));
  }

  function showView(key: string) {
    setSystem(key === "map");
    if (key === "map") setVisited(true);
    else inspectCurrent();
  }

  function showWhole(value: boolean) {
    setWholeWanted(value);
    if (!value) inspectCurrent();
  }

  return { inspectFile, changeScope, showView, showWhole };
}

/** The search and the steps through the results of one inspection. */
export function inspectionActions(summary: WorkspaceSummary, { selection, inspection, resultRef }: CodeMapWorkbenchState) {
  const { selected, originId, setOriginId, kind, setKind, term, setTerm } = selection;
  const { inspect, clear } = inspection;
  const revision = summary.repositories.find((item) => item.id === originId)?.revision ?? "";

  function search() {
    const value = term.trim();
    if (!value || !revision || selected.length > selectionLimit(summary)) return;
    const target = kind === "path" ? { path: value } : { query: value };
    inspect({ label: value, selection: { repository_ids: selected, repository_id: originId, revision, ...target } });
    // Move only on submission. A slow response must not steal focus after the user moves on.
    resultRef.current?.focus();
  }

  function open(start: ImpactStart, trail: ImpactStart[]) {
    setOriginId(start.selection.repository_id);
    setTerm("");
    inspect(start, trail);
    // The pressed button leaves the page with the old result, so the keyboard position moves to the new one.
    resultRef.current?.focus();
  }

  function retry(start: ImpactStart, trail: ImpactStart[]) {
    inspect(start, trail);
    // The pressed button leaves the page with the error. The search term stays as it is.
    resultRef.current?.focus();
  }

  return {
    search, open, retry,
    choose: (candidate: ImpactCandidate, trail: ImpactStart[]) => open(nodeStart(candidate, candidate.id, selected), trail),
    follow: (node: ImpactNode, trail: ImpactStart[]) => open(nodeStart(node, node.local_id, selected), trail),
    changeOrigin: (id: string) => { clear(); setOriginId(id); },
    changeKind: (next: SearchKind) => { clear(); setKind(next); },
  };
}
