import { text, useLocale } from "../../../i18n/index";
import { SegmentedTabs } from "../../../layout/SegmentedTabs";
import type { WorkspaceSummary } from "./api";
import { ChangeInsights } from "./ChangeInsights";
import { inspectionActions, mapViewActions } from "./codeMapActions";
import { selectionLimit } from "./codeMapModel";
import { CodeMapResult } from "./CodeMapResult";
import { CodeMapScope, RepositoryChoice } from "./CodeMapScope";
import { isReviewedFile, type ReviewPoint } from "./codeMapStarts";
import type { ImpactStart } from "./useCodeMap";
import { useCodeMapWorkbench, type CodeMapWorkbenchInput, type CodeMapWorkbenchState } from "./useCodeMapWorkbench";
import { ImpactScopeSwitch } from "./WholeChangeControls";
import { WorkspaceArchitecture } from "./WorkspaceArchitecture";

type ViewActions = ReturnType<typeof mapViewActions>;

export function CodeMapWorkbench({ onReload, ...input }: CodeMapWorkbenchInput & { onReload: () => void }) {
  const { workspaceId, summary, point, changed, whole, openMap } = input;
  const locale = useLocale();
  const workbench = useCodeMapWorkbench(input);
  const actions = mapViewActions(summary, point, workbench);
  const { selected } = workbench.selection;
  const { system, visited, canMap, pickerOpen, shownWhole } = workbench.view;
  const { state } = workbench.inspection;
  const asked = state.phase === "idle" ? null : state.start;
  const atReview = asked !== null
    && isReviewedFile(point, asked.selection.repository_id, asked.selection.revision, asked.selection.path);
  const pickerId = workbench.toolbarId + "-repos";
  return (
    <>
      {!point || (system && shownWhole) ? null : <StartingPoint point={point} separate={atReview ? null : asked} />}
      <WorkbenchToolbar workbench={workbench} actions={actions} pickerId={pickerId} repositoryCount={summary.repositories.length}
        hasWhole={Boolean(whole)} openMap={openMap} />
      {system ? <div id={pickerId} hidden={!pickerOpen && canMap}>
        <RepositoryChoice summary={summary} selected={selected} onSelected={actions.changeScope} onReload={onReload} />
      </div> : null}
      {visited && canMap ? (
        <SystemView workspaceId={workspaceId} summary={summary} workbench={workbench} actions={actions} onReload={onReload} />
      ) : null}
      {system && !canMap ? <p role="status">{text(locale, `Choose 1 to ${selectionLimit(summary)} repositories.`,
        `Wählen Sie 1 bis ${selectionLimit(summary)} Repositories aus.`)}</p> : null}
      {system ? null : (
        <InspectionView summary={summary} workbench={workbench} actions={actions} reviewed={Boolean(point)}
          changed={atReview ? changed : undefined} onReload={onReload} />
      )}
    </>
  );
}

/** Where the inspection starts; `separate` is an inspection that left the reviewed file. */
function StartingPoint({ point, separate }: { point: ReviewPoint; separate: ImpactStart | null }) {
  const locale = useLocale();
  return separate ? (
    <p>{text(locale, "Inspecting separately from the reviewed file", "Untersuchung unabhängig von der geprüften Datei")}
      {" · "}<code>{separate.label}</code>{" · "}<code>{separate.selection.revision.slice(0, 12)}</code></p>
  ) : (
    <p>{point.side === "before"
      ? text(locale, "Starting from the file before the change", "Ausgangspunkt vor der Änderung")
      : text(locale, "Starting from the file after the change", "Ausgangspunkt nach der Änderung")} · <code>{point.revision.slice(0, 12)}</code></p>
  );
}

function WorkbenchToolbar({ workbench, actions, pickerId, repositoryCount, hasWhole, openMap }: {
  workbench: CodeMapWorkbenchState; actions: ViewActions; pickerId: string; repositoryCount: number; hasWhole: boolean; openMap?: boolean;
}) {
  const locale = useLocale();
  const { system, canMap, pickerOpen, setPickerOpen, wholeWanted, shownWhole, retryWhole } = workbench.view;
  return (
    <div className="code-map__row code-map__toolbar">
      <SegmentedTabs size="small" idPrefix={workbench.toolbarId} label={text(locale, "Explore code", "Code erkunden")}
        tabs={[
          { key: "file", label: openMap ? text(locale, "File details", "Dateidetails") : text(locale, "Change impact", "Auswirkungen") },
          { key: "map", label: text(locale, "System map", "Systemkarte") },
        ]} value={system ? "map" : "file"} onChange={actions.showView} />
      {system ? <button type="button" className="code-map__button code-map__picker" aria-expanded={pickerOpen || !canMap}
        aria-controls={pickerId} aria-disabled={!canMap} onClick={() => { if (canMap) setPickerOpen(!pickerOpen); }}>
        Repos {workbench.selection.selected.length}/{repositoryCount}
      </button> : null}
      {system && canMap && hasWhole ? <ImpactScopeSwitch whole={wholeWanted} onWhole={actions.showWhole}
        onRetry={shownWhole?.unavailable ? retryWhole : undefined} /> : null}
    </div>
  );
}

function SystemView({ workspaceId, summary, workbench, actions, onReload }: {
  workspaceId: string; summary: WorkspaceSummary; workbench: CodeMapWorkbenchState; actions: ViewActions; onReload: () => void;
}) {
  const { labels, selected } = workbench.selection;
  const { system, shownWhole } = workbench.view;
  return (
    <div hidden={!system} className="code-map__system">
      {/* Outside the map, because leads also exist for files and repositories without an index. */}
      {shownWhole?.whole?.result ? <ChangeInsights insights={shownWhole.whole.result.insights ?? []}
        unavailable={shownWhole.whole.result.insights_unavailable === true} workspaceId={workspaceId} labels={labels}
        open={!shownWhole.whole.coverage.analyzed} /> : null}
      <WorkspaceArchitecture key={JSON.stringify(selected)} workspaceId={workspaceId} repositories={summary.repositories} labels={labels}
        selected={selected} overlay={workbench.overlay} onInspect={actions.inspectFile} onReload={onReload} />
    </div>
  );
}

function InspectionView({ summary, workbench, actions, reviewed, changed, onReload }: {
  summary: WorkspaceSummary; workbench: CodeMapWorkbenchState; actions: ViewActions; reviewed: boolean;
  changed?: ReadonlySet<string>; onReload: () => void;
}) {
  const locale = useLocale();
  const { repositories } = summary;
  const { selected, originId, kind, term, setTerm } = workbench.selection;
  const { search, open, retry, choose, follow, changeOrigin, changeKind } = inspectionActions(summary, workbench);
  const scope = (
    <CodeMapScope summary={summary} selected={selected} originId={originId} kind={kind} term={term}
      onSelected={actions.changeScope} onReload={onReload} onSearch={search} onTerm={setTerm}
      onOrigin={changeOrigin} onKind={changeKind} />
  );
  return (
    <>
      {reviewed && repositories.length <= selectionLimit(summary) ? (
        <details className="code-map__more">
          <summary>{text(locale, `Repositories and search (${selected.length}/${repositories.length})`,
            `Repositories und Suche (${selected.length}/${repositories.length})`)}</summary>
          {scope}
        </details>
      ) : scope}
      <CodeMapResult review={reviewed} changed={changed} rootRef={workbench.resultRef} state={workbench.inspection.state}
        repositories={repositories} onReload={onReload} onRetry={retry} onBack={open} onChoose={choose} onFollow={follow} />
    </>
  );
}
