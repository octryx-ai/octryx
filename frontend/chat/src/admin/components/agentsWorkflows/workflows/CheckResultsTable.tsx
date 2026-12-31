// Workflows → Check results: the latest checked turns across runtimes, blocked ones first. A row opens its reason.
import { useCallback, useEffect, useState, type MouseEvent } from "react";

import { useAdminNavigation } from "../../../../features/navigation/adminNavigation";
import { TableFrame } from "../../../../foundry/TableFrame";
import { formatLocaleDateTime, localTimeZone, useLocale } from "../../../../i18n/index";
import { SegmentedTabs } from "../../../../layout/SegmentedTabs";
import type { ReadJsonFn } from "../../../hooks/useAdminTabLoader.types";
import { Badge } from "../awBadges";
import { useRemembered } from "../rememberedState";
import { CheckResultPanel } from "./CheckResultPanel";
import {
  filterCheckResults, filterValues, linkedWorkflowId, NO_CHECK_FILTER, orderCheckResults, stateCounts, workflowIdsByKey,
  type CheckFilter,
} from "./checkResultsModel";
import { checkStateKind } from "./checkStateKind";
import { checkTypeText, checkWords } from "./checksText";
import { FilterSummary, LoadFailure } from "./WorkflowFeedback";
import type { WorkflowProblem } from "./workflowProblems";
import {
  CHECK_RESULTS_PATH, checkStateLabel, failedCheckLabel, readCheckResults, readWorkflowsOverview, runtimeLabel,
  WORKFLOWS_OVERVIEW_PATH, type CheckResultRow,
} from "./workflowsModel";

const RESULTS_LIMIT = 100;
const ALL_STATES = "all";
const asIs = (value: string) => value;

type FiltersProps = { rows: CheckResultRow[]; filter: CheckFilter; onChange: (patch: Partial<CheckFilter>) => void };

function CheckFilters({ rows, filter, onChange }: FiltersProps) {
  const locale = useLocale();
  const words = checkWords(locale);
  const select = (label: string, any: string, key: keyof CheckFilter, values: string[], name: (value: string) => string) => (
    <select className="admin-users__toolbar-select" aria-label={label} value={filter[key]}
      onChange={(event) => onChange({ [key]: event.target.value })}>
      <option value="">{any}</option>
      {values.map((value) => <option key={value} value={value}>{name(value)}</option>)}
    </select>
  );
  const states = stateCounts(rows, filter).map(({ state, count }) => ({
    key: state, label: checkStateLabel(state, locale), count, testId: `check-state-${state}`,
  }));
  const all = {
    key: ALL_STATES, label: words.all, count: filterCheckResults(rows, { ...filter, state: "" }).length, testId: "check-state-all",
  };
  return (
    <>
      <SegmentedTabs label={words.byResult} idPrefix="checks-state" panelId={`checks-state-panel-${filter.state || ALL_STATES}`} value={filter.state || ALL_STATES} tabs={[all, ...states]}
        onChange={(key) => onChange({ state: key === ALL_STATES ? "" : key })} />
      <div className="aw-toolbar" role="group" aria-label={words.filters}>
        {select(words.workflow, words.anyWorkflow, "workflow", filterValues(rows, "workflowKey", filter.workflow), asIs)}
        {select(words.runtime, words.anyRuntime, "runtime", filterValues(rows, "runtime", filter.runtime), runtimeLabel)}
      </div>
    </>
  );
}

function CheckRows({ rows, onOpen }: { rows: CheckResultRow[]; onOpen: (row: CheckResultRow) => void }) {
  const locale = useLocale();
  const words = checkWords(locale);
  const headings = [words.when, words.session, words.workflow, words.runtime, words.result, words.reason]
    .map((label) => ({ id: label, label }));
  // The button takes the focus first, so closing the panel returns to this row however it was opened.
  const open = (event: MouseEvent<HTMLElement>, row: CheckResultRow) => {
    event.currentTarget.querySelector<HTMLElement>("button")?.focus();
    onOpen(row);
  };
  return (
    <div data-testid="check-results">
      <TableFrame caption={words.title} headings={headings} tableClass="admin-panel__table aw-cards aw-table" hiddenClass="ds-visually-hidden">
        <tbody role="rowgroup">
          {rows.map((row) => (
            <tr key={row.id} role="row" data-testid={`check-row-${row.id}`} onClick={(event) => open(event, row)}>
              <td role="cell" data-l={words.when}>{formatLocaleDateTime(locale, row.createdAt, localTimeZone(), "–")}</td>
              <td role="cell" data-l={words.session} className="aw-mono">{row.sessionId ? row.sessionId.slice(0, 8) : "–"}</td>
              <td role="cell" data-l={words.workflow} className="aw-mono">{row.workflowKey}</td>
              <td role="cell" data-l={words.runtime}>{runtimeLabel(row.runtime)}</td>
              <td role="cell" data-l={words.result}><Badge kind={checkStateKind(row.state)}>{checkStateLabel(row.state, locale)}</Badge></td>
              <td role="cell" data-l={words.reason}>
                <button type="button" className="ds-link-button aw-row-action" aria-haspopup="dialog">
                  {failedCheckLabel(row, (type) => checkTypeText(locale, type)) || words.viewChecks}
                </button>
              </td>
            </tr>
          ))}
        </tbody>
      </TableFrame>
    </div>
  );
}

function useCheckResults(readJson: ReadJsonFn) {
  const [rows, setRows] = useState<CheckResultRow[] | null>(null);
  const [workflowIds, setWorkflowIds] = useState<Map<string, string | null> | null>(null);
  const [problem, setProblem] = useState<WorkflowProblem | null>(null);
  const [loading, setLoading] = useState(false);
  const load = useCallback(async () => {
    setLoading(true);
    // Only for the link to the definition: without it the panel says so and leads to the list instead.
    readJson<unknown>(WORKFLOWS_OVERVIEW_PATH)
      .then((raw) => setWorkflowIds(workflowIdsByKey(readWorkflowsOverview(raw).flows)), () => undefined);
    try {
      setRows(orderCheckResults(readCheckResults(await readJson<unknown>(`${CHECK_RESULTS_PATH}?limit=${RESULTS_LIMIT}`))));
      setProblem(null);
    } catch (error) {
      setProblem({ action: "loadChecks", error });
    } finally {
      setLoading(false);
    }
  }, [readJson]);
  useEffect(() => { void load(); }, [load]);
  return { rows, workflowIds, problem, loading, load };
}

export function CheckResultsTable({ readJson }: { readJson: ReadJsonFn }) {
  const { openAdminTab } = useAdminNavigation();
  const locale = useLocale();
  const words = checkWords(locale);
  const { rows, workflowIds, problem, loading, load } = useCheckResults(readJson);
  const [filter, setFilter] = useRemembered<CheckFilter>("checks.filter", NO_CHECK_FILTER);
  const [selected, setSelected] = useState<CheckResultRow | null>(null);
  const shown = rows ? filterCheckResults(rows, filter) : [];
  const labels = [filter.state && checkStateLabel(filter.state, locale), filter.workflow, filter.runtime && runtimeLabel(filter.runtime)]
    .filter(Boolean);
  const state = filter.state || ALL_STATES;

  return (
    <div className="workflows-view" role="tabpanel" id="workflows-panel-checks" aria-labelledby="workflows-tab-checks">
      <p className="admin-panel__hint">{words.about}{rows?.length === RESULTS_LIMIT ? words.latestOnly(RESULTS_LIMIT) : ""}</p>
      {problem ? <LoadFailure problem={problem} busy={loading} onReload={() => void load()} /> : null}
      {!rows && !problem ? <p className="admin-panel__hint" role="status">{words.loading}</p> : null}
      {rows?.length === 0 ? <div className="admin-panel__empty-state">{words.empty}</div> : null}
      {rows?.length ? (
        <>
          <CheckFilters rows={rows} filter={filter} onChange={(patch) => setFilter((current) => ({ ...current, ...patch }))} />
          <FilterSummary summary={words.shown(shown.length, rows.length)} labels={labels} onReset={() => setFilter(NO_CHECK_FILTER)} />
          <div className="workflows-results" role="tabpanel" id={`checks-state-panel-${state}`} aria-labelledby={`checks-state-tab-${state}`}>
            {shown.length ? <CheckRows rows={shown} onOpen={setSelected} /> : (
              <div className="admin-panel__empty-state">{words.noMatch}</div>
            )}
          </div>
        </>
      ) : null}
      {selected ? (
        <CheckResultPanel row={selected} linksKnown={workflowIds !== null}
          workflowId={workflowIds ? linkedWorkflowId(workflowIds, selected.workflowKey) : null}
          onWorkflows={() => openAdminTab("workflowList")} onClose={() => setSelected(null)} />
      ) : null}
    </div>
  );
}
