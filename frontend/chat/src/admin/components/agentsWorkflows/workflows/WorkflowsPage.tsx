// Agents & workflows → Workflows: the list of workflows (they run in phases) and Check results as a tab. The list is
// the entry; a row opens that workflow in the designer (`tab=workflowDesigner`), which takes the whole window until
// "← All workflows". Page ids address the views: `tab=workflowList` is the list, `tab=workflowChecks` the results; a
// link with `phased` opens its workflow directly. "New workflow" starts an empty canvas (Start and End).
import { useState, type ReactNode } from "react";

import { ConfirmDialog } from "../../../../features/confirm/ConfirmDialog";
import type { AdminTab } from "../../../../features/governance/adminPanelTypes.governance";
import { useAdminNavigation } from "../../../../features/navigation/adminNavigation";
import { useLocale } from "../../../../i18n/index";
import { SegmentedTabs } from "../../../../layout/SegmentedTabs";
import type { ReadJsonFn } from "../../../hooks/useAdminTabLoader.types";
import "../agentsWorkflows.css";
import "../../../../features/settingsKit/adminChannels.css";
import "./workflowsPage.css";
import { PhasedWorkflowEditor } from "../canvas/PhasedWorkflowEditor";
import { PHASED_CREATE_PATH, type PhasedView } from "../canvas/phasedWorkflowModel";
import { useReturnPlace } from "../rememberedState";
import { CheckResultsTable } from "./CheckResultsTable";
import { useWorkflowListState, type WorkflowListState } from "./useWorkflowListState";
import { WorkflowListView } from "./WorkflowListView";
import { listUrl, listedWorkflows, readListView, type ListedWorkflow, type OpenWorkflow, type WorkflowsListView } from "./workflowListModel";
import { workflowProblemText } from "./workflowProblems";
import { workflowWords } from "./workflowsText";

export type WorkflowsView = "list" | "checks" | "designer";

const VIEW_PAGES: Record<string, AdminTab> = { list: "workflowList", checks: "workflowChecks" };

type WorkflowsPageProps = { view: WorkflowsView; readJson: ReadJsonFn };

// The address decides what is open, so another visit to the same page (Back, the header link) reads it again.
export function WorkflowsPage(props: WorkflowsPageProps) {
  const { visit } = useAdminNavigation();
  return <VisitedWorkflowsPage key={visit} {...props} />;
}

function VisitedWorkflowsPage({ view, readJson }: WorkflowsPageProps) {
  const { openAdminTab } = useAdminNavigation();
  const words = workflowWords(useLocale());
  const [listView, setListView] = useState<WorkflowsListView>(() => readListView(window.location.search));
  // An open workflow takes the whole window: no tabs, no list, no filters; its editor has "← All workflows". The
  // designer page is always the canvas.
  const canvas = view === "designer" || (view === "list" && listView === "canvas");
  return (
    <div className={`aw-page${canvas ? " aw-page--canvas" : ""}`} data-testid="workflows-page">
      {canvas ? null : (
        <div className="aw-tabs-host">
          <SegmentedTabs label={words.viewsLabel} idPrefix="workflows" panelId={`workflows-panel-${view}`} value={view}
            onChange={(key) => { if (VIEW_PAGES[key]) openAdminTab(VIEW_PAGES[key]); }}
            tabs={[{ key: "list", label: words.listView }, { key: "checks", label: words.checksView }]} />
        </div>
      )}
      {view === "checks" ? (
        <CheckResultsTable readJson={readJson} />
      ) : (
        <WorkflowList readJson={readJson} listView={view === "designer" ? "canvas" : listView}
          onListView={setListView} designer={view === "designer"} />
      )}
    </div>
  );
}

type WorkflowListProps = {
  readJson: ReadJsonFn;
  listView: WorkflowsListView;
  onListView: (view: WorkflowsListView) => void;
  // The designer page (`tab=workflowDesigner`): a workflow that runs in phases, or the start of a new one.
  designer?: boolean;
};

// "New workflow": a draft that runs in phases with a Start and an End, opened in the designer.
async function createPhased(
  readJson: ReadJsonFn, state: WorkflowListState, setCreating: (value: boolean) => void,
  openWorkflow: (next: OpenWorkflow) => void,
) {
  setCreating(true);
  state.setProblem(null);
  try {
    const created = await readJson<PhasedView>(PHASED_CREATE_PATH, {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ title: "New workflow" }),
    });
    openWorkflow(created.flow_id);
  } catch (error) {
    state.setProblem({ action: "create", error });
  } finally {
    setCreating(false);
  }
}

function WorkflowList({ readJson, listView, onListView, designer = false }: WorkflowListProps) {
  const state = useWorkflowListState(readJson);
  const { openAdminTab, overview, open, setOpen, leave, load } = state;
  const items = overview ? listedWorkflows(overview) : [];
  const keepPlace = useReturnPlace("workflows", Boolean(overview) && listView !== "canvas");

  // The address carries the open workflow; none is the list.
  const switchTo = (next: OpenWorkflow) => {
    window.history.replaceState(window.history.state, "", listUrl(window.location.href, next ? "canvas" : "table", next));
    setOpen(next);
    onListView(next ? "canvas" : "table");
  };
  const openWorkflow = (next: OpenWorkflow) => {
    switchTo(next);
    if (next && !designer) openAdminTab("workflowDesigner");
  };
  const openItem = (item: ListedWorkflow) => leave(() => openWorkflow(item.id));
  const toList = () => leave(() => {
    switchTo(null);
    if (designer) openAdminTab("workflowList");
    void load();
  });
  const [creating, setCreating] = useState(false);
  const newWorkflow = () => leave(() => createPhased(readJson, state, setCreating, openWorkflow));
  const confirmLeave = <LeaveConfirm state={state} />;

  if (listView === "canvas") {
    return (
      <WorkflowCanvasView state={state} designer={designer} shown={open} creating={creating}
        newWorkflow={newWorkflow} toList={toList} readJson={readJson} confirmLeave={confirmLeave} />
    );
  }
  return (
    <WorkflowListView state={state} items={items} creating={creating} newWorkflow={newWorkflow} confirmLeave={confirmLeave}
      openItem={(item) => { keepPlace(`workflow-row-${item.key}`); openItem(item); }} />
  );
}

function LeaveConfirm({ state: { pendingLeave, setPendingLeave } }: { state: WorkflowListState }) {
  const words = workflowWords(useLocale());
  return pendingLeave ? (
    <ConfirmDialog title={words.leaveTitle} confirmLabel={words.leaveConfirm} onCancel={() => setPendingLeave(null)}
      onConfirm={() => { const action = pendingLeave; setPendingLeave(null); action(); }}>
      <p>{words.leaveBody}</p>
    </ConfirmDialog>
  ) : null;
}

type CanvasViewProps = {
  state: WorkflowListState; designer: boolean; shown: OpenWorkflow; creating: boolean;
  newWorkflow: () => void; toList: () => void; readJson: ReadJsonFn; confirmLeave: ReactNode;
};

function WorkflowCanvasView({
  state, designer, shown, creating, newWorkflow, toList, readJson, confirmLeave,
}: CanvasViewProps) {
  const { problem, setDirty } = state;
  const locale = useLocale();
  const words = workflowWords(locale);
  return (
    <>
      {designer && !shown ? (
        <div className="flow-builder aw-designer-start" data-testid="designer">
          <div className="flow-builder__topbar">
            <div className="flow-builder__title-block">
              <span className="admin-panel__eyebrow">{words.designer}</span>
              <h2>{words.designerStart}</h2>
            </div>
            <div className="flow-builder__header-actions">
              <button type="button" className="admin-panel__action-btn" onClick={toList}>{words.backToList}</button>
              <button type="button" className="admin-panel__action-btn admin-panel__action-btn--primary" data-testid="designer-new"
                disabled={creating} onClick={newWorkflow}>{words.newWorkflow}</button>
            </div>
          </div>
          {problem ? <p className="admin-panel__error" role="alert">{workflowProblemText(locale, problem)}</p> : null}
        </div>
      ) : null}
      {shown ? (
        <PhasedWorkflowEditor key={shown} flowId={shown} readJson={readJson} onDirtyChange={setDirty} onBack={toList} />
      ) : null}
      {confirmLeave}
    </>
  );
}
