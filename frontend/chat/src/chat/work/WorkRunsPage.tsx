import { useState } from "react";

import { text, useLocale } from "../../i18n/index";
import { LoadingState } from "../../layout/LoadingState";
import { StatusLabel } from "../../layout/StatusLabel";
import { chatSessionHref } from "../../features/workflowRun/workflowRunModel";
import { RunTokensPanel } from "../workflowRun/RunTokens";
import { rememberRunOrigin, tabStore } from "../workflowRun/runReturnAddress";
import { hasSeat } from "../../features/cost/seatEquivalent";
import { useWorkRuns } from "./useWorkRuns";
import { useCanManageWork } from "./workAccess";
import { newChatHref } from "./workNewChatLink";
import { WorkListRefresh } from "./WorkListRefresh";
import { WorkRunsTable } from "./WorkRunsTable";
import { WorkRunsTime } from "./WorkRunsTime";
import {
  currentSearch, filterRuns, matchesStatus, NO_RUN_FILTERS, orderRuns, readMarkedRun, readRunFilters, repeatedRunIds,
  STATUS_FILTERS, workflowOptions, writeRunsAddress, type RunFilters, type RunStatusFilter,
} from "./workRunsList";
import { costText, runName, runSeat, runTone, splitRuns, totalCost, totalSeat, type WorkRunRow } from "./workRunsModel";
import { runLabelText } from "./workRunsStatusText";
import {
  runApiTotalText, runProblemText, runSeatSentence, runSeatShort, runStateCounts, runStatusText, runWaitingHeading, runWaitingText,
} from "./workRunsText";

type WorkRunsPageProps = {
  projectId?: string | null;
  reloadKey?: string | number;
  // Reloads the whole Work page, these runs included (through `reloadKey`); without it only the runs.
  onRefresh?: () => void;
  onOpenWorkItems?: () => void;
};
type OpenRun = (run: WorkRunRow) => void;

function WaitingRuns({ waiting, onOpen }: { waiting: WorkRunRow[]; onOpen: OpenRun }) {
  const locale = useLocale();
  return (
    <section className="work-runs__waiting" aria-label={text(locale, "Waiting for you", "Wartet auf Sie")}>
      <h2 className="work-runs__heading">{runWaitingHeading(locale, waiting.length)}</h2>
      {waiting.map((run) => (
        <article className="work-runs__card" key={run.id} data-testid="work-runs-waiting">
          <div className="work-runs__card-main">
            <strong className="work-runs__name">{runName(run)}</strong>
            <span className="work-runs__why">{runWaitingText(locale, run)}</span>
            {run.created_at ? (
              <span className="work-runs__why">
                {text(locale, "Started", "Gestartet")} <WorkRunsTime value={run.created_at} mode="dateTime" />
              </span>
            ) : null}
          </div>
          <StatusLabel label={runStatusText(locale, run)} tone={runTone(run)} />
          {run.cost ? <span className="work-runs__cost">API {costText(run.cost)}</span> : null}
          {hasSeat(runSeat(run)) ? (
            <span className="work-runs__cost" title={runSeatSentence(locale, runSeat(run))}>{runSeatShort(locale, runSeat(run))}</span>
          ) : null}
          {run.session_id ? (
            <a className="work-area__button work-area__button--primary" href={chatSessionHref(run.session_id)} onClick={() => onOpen(run)}>
              {run.status === "paused" ? text(locale, "Open", "Öffnen") : text(locale, "Open decision", "Entscheidung öffnen")}
            </a>
          ) : (
            <span className="work-runs__why">
              {text(locale, "No chat is linked to this run, so it cannot be opened here.",
                "Mit diesem Lauf ist kein Chat verknüpft, daher kann er hier nicht geöffnet werden.")}
            </span>
          )}
        </article>
      ))}
    </section>
  );
}

function RunFiltersBar({ runs, filters, onChange }: { runs: WorkRunRow[]; filters: RunFilters; onChange: (next: RunFilters) => void }) {
  const locale = useLocale();
  return (
    <div className="work-runs__filters" role="group" aria-label={text(locale, "Filter runs", "Läufe filtern")}>
      <label className="work-runs__filter">
        <span>Status</span>
        <select className="admin-users__toolbar-select" value={filters.status}
          onChange={(event) => onChange({ ...filters, status: event.target.value as RunStatusFilter })}>
          {STATUS_FILTERS.map(({ value, label }) => (
            <option key={value} value={value}>
              {`${runLabelText(locale, label)} (${runs.filter((run) => matchesStatus(run, value)).length})`}
            </option>
          ))}
        </select>
      </label>
      <label className="work-runs__filter">
        <span>Workflow</span>
        <select className="admin-users__toolbar-select" value={filters.workflow}
          onChange={(event) => onChange({ ...filters, workflow: event.target.value })}>
          <option value="">{text(locale, "All workflows", "Alle Workflows")}</option>
          {workflowOptions(runs).map(({ value, label }) => <option key={value} value={value}>{label}</option>)}
        </select>
      </label>
    </div>
  );
}

// Where the runs stand, from what they recorded; what is only planned is under Plans.
function RunStates({ runs }: { runs: WorkRunRow[] }) {
  const locale = useLocale();
  return (
    <p className="work-runs__states" data-testid="work-runs-states">
      <span>{text(locale, "Recorded state:", "Erfasster Stand:")}</span>
      {runStateCounts(locale, runs).map(({ status, label, count }) => (
        <span key={status} className={`work-runs__state work-runs__state--${status}`}><strong>{count}</strong> {label}</span>
      ))}
    </p>
  );
}

function DefinitionsLink({ projectId }: { projectId?: string | null }) {
  const locale = useLocale();
  const canManage = useCanManageWork();
  if (!canManage) return null;
  const workspace = projectId ? `&workspace_id=${encodeURIComponent(projectId)}` : "";
  return (
    <p className="work-runs__guide">
      <a href={`/chat?area=workflows&tab=workflowList${workspace}`} data-testid="work-runs-definitions">
        {text(locale, "Open workflow definitions", "Workflow-Definitionen öffnen")}
      </a>
    </p>
  );
}

function RunsError({ error, stale, busy, onRetry }: { error: string; stale: boolean; busy: boolean; onRetry: () => void }) {
  const locale = useLocale();
  return (
    <div className="work-area__error work-runs__error" role="alert" data-testid="work-runs-error">
      <span>
        {runProblemText(locale, error)}
        {stale ? ` ${text(locale, "The runs below may be out of date.", "Die Läufe unten sind möglicherweise veraltet.")}` : ""}
      </span>
      <button type="button" className="work-area__button" aria-disabled={busy} onClick={() => { if (!busy) onRetry(); }}>
        {busy ? text(locale, "Loading…", "Wird geladen…") : text(locale, "Load again", "Erneut laden")}
      </button>
    </div>
  );
}

function RunsTotal({ runs }: { runs: WorkRunRow[] }) {
  const locale = useLocale();
  const total = totalCost(runs);
  const seat = totalSeat(runs);
  if (!(total > 0) && !hasSeat(seat)) return null;
  return (
    <p className="work-runs__total" data-testid="work-runs-total">
      {total > 0 ? <span>{runApiTotalText(locale, total, runs.length)}</span> : null}
      {hasSeat(seat) ? <span>{runSeatSentence(locale, seat)}.</span> : null}
    </p>
  );
}

function NoRuns({ projectId, onOpenWorkItems }: Pick<WorkRunsPageProps, "projectId" | "onOpenWorkItems">) {
  const locale = useLocale();
  return (
    <div className="work-empty">
      <div className="work-empty__eyebrow">{text(locale, "Runs", "Läufe")}</div>
      <h2>{text(locale, "No runs yet", "Noch keine Läufe")}</h2>
      <p>
        {text(locale, "Start a workflow from a work item or from the chat; its runs show here with step, result and cost.",
          "Starten Sie einen Workflow aus einem Vorgang oder aus dem Chat; seine Läufe erscheinen hier mit Schritt, Ergebnis und Kosten.")}
      </p>
      <div className="work-empty__actions">
        {onOpenWorkItems ? (
          <button type="button" className="work-area__button work-area__button--primary" onClick={onOpenWorkItems}>
            {text(locale, "Open work items", "Vorgänge öffnen")}
          </button>
        ) : null}
        <a className="work-area__button" href={newChatHref(projectId)}>{text(locale, "Open a new chat", "Neuen Chat öffnen")}</a>
      </div>
    </div>
  );
}

function NoMatchingRuns({ onClear }: { onClear: () => void }) {
  const locale = useLocale();
  return (
    <div className="work-empty" role="status">
      <h2>{text(locale, "No run matches these filters", "Kein Lauf passt zu diesen Filtern")}</h2>
      <button type="button" className="work-area__button" onClick={onClear}>
        {text(locale, "Clear filters", "Filter zurücksetzen")}
      </button>
    </div>
  );
}

// Work › Runs: what waits for the person first, then every run with its step, result and cost.
export function WorkRunsPage({ projectId, reloadKey, onRefresh, onOpenWorkItems }: WorkRunsPageProps) {
  const locale = useLocale();
  const { runs, error, busy, retry } = useWorkRuns(projectId, reloadKey);
  const [chosen, setChosen] = useState<RunFilters>(() => readRunFilters(currentSearch()));
  const [markedRun, setMarkedRun] = useState(() => readMarkedRun(currentSearch()));
  const [tokensOf, setTokensOf] = useState<WorkRunRow | null>(null);

  if (runs === null && !error) return <LoadingState label={text(locale, "runs", "Läufe")} rows={5} onRetry={retry} />;

  const all = runs ?? [];
  // A workflow the list does not have (another Workspace's) filters nothing.
  const filters = all.some((run) => run.workflow_key === chosen.workflow) ? chosen : { ...chosen, workflow: "" };
  const shown = orderRuns(filterRuns(all, filters));
  const { waiting } = splitRuns(shown);

  const changeFilters = (next: RunFilters) => {
    setChosen(next);
    writeRunsAddress(next, markedRun);
  };
  const openRun: OpenRun = (run) => {
    setMarkedRun(run.id);
    writeRunsAddress(filters, run.id);
    rememberRunOrigin(tabStore(), run.id, currentSearch());
  };

  return (
    <div className="work-runs" data-testid="work-runs">
      {error ? <RunsError error={error} stale={all.length > 0} busy={busy} onRetry={retry} /> : null}
      {runs ? (
        <div className="work-list-head">
          {all.length > 0 ? <RunFiltersBar runs={all} filters={filters} onChange={changeFilters} /> : null}
          <WorkListRefresh label={text(locale, "Refresh runs", "Läufe aktualisieren")} busy={busy} onRefresh={onRefresh ?? retry} />
        </div>
      ) : null}
      {all.length > 0 ? <RunStates runs={all} /> : null}
      {waiting.length ? <WaitingRuns waiting={waiting} onOpen={openRun} /> : null}

      {all.length === 0 && !error ? <NoRuns projectId={projectId} onOpenWorkItems={onOpenWorkItems} /> : null}
      {all.length > 0 && shown.length === 0 ? <NoMatchingRuns onClear={() => changeFilters(NO_RUN_FILTERS)} /> : null}

      {shown.length > 0 ? (
        <>
          <DefinitionsLink projectId={projectId} />
          <WorkRunsTable runs={shown} repeated={repeatedRunIds(all)} markedRun={markedRun} onOpen={openRun} onTokens={setTokensOf} />
        </>
      ) : null}
      {tokensOf ? <RunTokensPanel runId={tokensOf.id} title={runName(tokensOf)} onClose={() => setTokensOf(null)} /> : null}
      <RunsTotal runs={shown} />
    </div>
  );
}
