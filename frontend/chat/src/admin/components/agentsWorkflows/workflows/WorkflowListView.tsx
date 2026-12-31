// The list view of the Workflows page: search, the quick views by state, the folded filters and the table.
import type { ReactNode } from "react";

import { useLocale } from "../../../../i18n/index";
import { SegmentedTabs } from "../../../../layout/SegmentedTabs";
import type { WorkflowListState } from "./useWorkflowListState";
import { FilterSummary, LoadFailure } from "./WorkflowFeedback";
import { WorkflowFilters } from "./WorkflowFilters";
import {
  ACTIVITY_FILTERS, activeFilterLabels, activityCount, filterListed, type ActivityFilter, type ListFilter,
  type ListedWorkflow,
} from "./workflowListModel";
import { workflowProblemText, type WorkflowProblem } from "./workflowProblems";
import { WorkflowTable } from "./WorkflowTable";
import { workflowWords } from "./workflowsText";

type ListViewProps = {
  state: WorkflowListState; items: ListedWorkflow[]; creating: boolean; newWorkflow: () => void;
  openItem: (item: ListedWorkflow) => void; confirmLeave: ReactNode;
};

export function WorkflowListView({ state, items, creating, newWorkflow, openItem, confirmLeave }: ListViewProps) {
  const { filtersOpen, query, capability, setCapability, scope, setScope, showTestFlows, setShowTestFlows, activity,
    chooseActivity, keptIds, resetFilters, problem, overview } = state;
  const locale = useLocale();
  const words = workflowWords(locale);
  const filter: ListFilter = { query, capability, scope, showTestFlows, activity, keptIds };
  const rows = filterListed(items, filter);
  const total = filterListed(items, { query: "", capability: "", scope: "all", showTestFlows }).length;
  const inRow = Boolean(problem?.flowId) && rows.some((item) => item.id === problem?.flowId);
  return (
    <div className="workflows-view" role="tabpanel" id="workflows-panel-list" aria-labelledby="workflows-tab-list">
      <div className="aw-list-head">
        <WorkflowToolbar state={state} creating={creating} newWorkflow={newWorkflow} />
        {filtersOpen ? (
          <WorkflowFilters capability={capability} onCapability={setCapability}
            scope={scope} onScope={setScope} showTestFlows={showTestFlows} onShowTestFlows={setShowTestFlows} />
        ) : null}
        {problem && !inRow ? <PageProblem state={state} problem={problem} /> : null}
        {!overview && !problem ? <p className="admin-panel__hint" role="status">{words.loading}</p> : null}
        {items.length ? (
          <SegmentedTabs label={words.activityLabel} idPrefix="workflows-activity" panelId={`workflows-activity-panel-${activity}`} value={activity}
            onChange={(key) => chooseActivity(key as ActivityFilter)}
            tabs={ACTIVITY_FILTERS.map((key) => ({
              key, label: words.activity[key], count: activityCount(items, filter, key), testId: `workflows-activity-${key}`,
            }))} />
        ) : null}
        {overview ? (
          <FilterSummary summary={words.shown(rows.length, total)} labels={activeFilterLabels(filter, locale)} onReset={resetFilters} />
        ) : null}
      </div>
      {overview ? <Results state={state} rows={rows} filtered={items.length > 0} openItem={openItem} /> : null}
      {confirmLeave}
    </div>
  );
}

function PageProblem({ state, problem }: { state: WorkflowListState; problem: WorkflowProblem }) {
  const locale = useLocale();
  if (problem.action === "load") {
    return <LoadFailure problem={problem} busy={state.loading} onReload={() => void state.load()} />;
  }
  return <p className="admin-panel__error" role="alert">{workflowProblemText(locale, problem)}</p>;
}

type ResultsProps = {
  state: WorkflowListState; rows: ListedWorkflow[]; filtered: boolean; openItem: (item: ListedWorkflow) => void;
};

function Results({ state, rows, filtered, openItem }: ResultsProps) {
  const { overview, activity, toggleActive, switchingIds, problem } = state;
  const words = workflowWords(useLocale());
  if (!filtered) return <div className="admin-panel__empty-state">{words.empty}</div>;
  return (
    <div className="workflows-results" role="tabpanel" id={`workflows-activity-panel-${activity}`}
      aria-labelledby={`workflows-activity-tab-${activity}`}>
      {rows.length ? (
        <>
          <p className="admin-panel__hint" data-testid="workflow-active-hint">{words.switchHint}</p>
          <WorkflowTable items={rows} usageWindowDays={overview?.usageWindowDays ?? 30} onOpen={openItem}
            onToggleActive={(item, active) => void toggleActive(item, active)} busyIds={switchingIds} problem={problem} />
        </>
      ) : <div className="admin-panel__empty-state">{words.noMatch}</div>}
    </div>
  );
}

type ToolbarProps = { state: WorkflowListState; creating: boolean; newWorkflow: () => void };

function WorkflowToolbar({ state, creating, newWorkflow }: ToolbarProps) {
  const { query, setQuery, filtersOpen, setFiltersOpen, capability, scope, showTestFlows } = state;
  const words = workflowWords(useLocale());
  const used = [capability, scope !== "all", showTestFlows].filter(Boolean).length;
  return (
    <div className="aw-toolbar">
      <input className="admin-users__toolbar-input" value={query} aria-label={words.search}
        placeholder={words.searchPlaceholder} onChange={(event) => setQuery(event.target.value)} />
      <button type="button" className="admin-panel__action-btn" aria-expanded={filtersOpen} aria-controls="workflows-filters"
        onClick={() => setFiltersOpen((current) => !current)}>
        {filtersOpen ? words.hideFilters : used ? `${words.filters} (${used})` : words.filters}
      </button>
      <span className="aw-toolbar__spacer" />
      <button type="button" className="admin-panel__action-btn admin-panel__action-btn--primary" data-testid="designer-new"
        disabled={creating} onClick={newWorkflow} title={words.newWorkflowHint}>
        {words.newWorkflow}
      </button>
    </div>
  );
}
