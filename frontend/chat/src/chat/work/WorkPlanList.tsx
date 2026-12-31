import { useEffect, useRef, useState, type Dispatch, type MutableRefObject, type SetStateAction } from "react";

import { text, useLocale } from "../../i18n/index";
import { loadChangePlanSummaries } from "./workPlanListApi";
import { DEFAULT_PLAN_LIST_FILTER, errorMessage, nextReviewPlanId, oldestPlansFirst, planListQuery, planStatusChips, planTotal, type WorkPlanListFilter, type WorkPlanListMode } from "./workPlanListModel";
import type { WorkChangePlanList, WorkChangePlanListQuery, WorkChangePlanSummary } from "./workPlanListTypes";
import { WorkPlanTable } from "./WorkPlanTable";
import { planDemandText, planEmptyText, planProblemText, planStatusText } from "./workPlansText";
import "./workPlanList.css";
import { LoadingState } from "../../layout/LoadingState";

type WorkPlanListProps = {
  mode: WorkPlanListMode;
  projectId?: string;
  // Changes on Refresh and after a plan decision or new version; the list then reloads in place.
  reloadKey: string | number;
  selectedPlanId: string | null;
  onOpenPlan: (plan: WorkChangePlanSummary) => void;
  onOpenWorkItems?: () => void;
  load?: (query: WorkChangePlanListQuery) => Promise<WorkChangePlanList>;
};

type PlanPageSetters = {
  setRows: Dispatch<SetStateAction<WorkChangePlanSummary[]>>;
  setCursor: Dispatch<SetStateAction<string | null>>;
  setLoadingMore: Dispatch<SetStateAction<boolean>>;
  setError: Dispatch<SetStateAction<string | null>>;
};

// The next page joins the rows without repeating one; a newer first-page request wins.
async function loadMorePlans(
  { mode, projectId = "", load = loadChangePlanSummaries }: WorkPlanListProps,
  filter: WorkPlanListFilter,
  cursor: string,
  request: MutableRefObject<number>,
  { setRows, setCursor, setLoadingMore, setError }: PlanPageSetters,
) {
  const current = request.current;
  setLoadingMore(true);
  try {
    const next = planListQuery(mode, filter, cursor);
    const page = await load(projectId ? { ...next, projectId } : next);
    if (current !== request.current) return;
    setRows((existing) => {
      const seen = new Set(existing.map((row) => row.id));
      return [...existing, ...page.items.filter((row) => !seen.has(row.id))];
    });
    setCursor(page.next_cursor);
  } catch (err) {
    if (current === request.current) setError(errorMessage(err, "More Change Plans could not be loaded."));
  } finally {
    setLoadingMore(false);
  }
}

function useWorkPlanRows(props: WorkPlanListProps, filter: WorkPlanListFilter) {
  const { mode, projectId = "", reloadKey, load = loadChangePlanSummaries } = props;
  const [rows, setRows] = useState<WorkChangePlanSummary[]>([]);
  const [counts, setCounts] = useState<Record<string, number>>({});
  const [cursor, setCursor] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [loadingMore, setLoadingMore] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [attempt, setAttempt] = useState(0);
  const request = useRef(0);
  const shownQuery = useRef("");

  useEffect(() => {
    const current = ++request.current;
    const base = planListQuery(mode, filter);
    const query = projectId ? { ...base, projectId } : base;
    const queryKey = JSON.stringify(query);
    // A reload of the same query keeps the rows on screen until the fresh page arrives; a new
    // view or filter starts from the loading state.
    if (queryKey !== shownQuery.current) setLoading(true);
    shownQuery.current = queryKey;
    setError(null);
    load(query)
      .then((page) => {
        if (current !== request.current) return;
        setRows(page.items);
        setCounts(page.status_counts);
        setCursor(page.next_cursor);
      })
      .catch((err: unknown) => {
        if (current !== request.current) return;
        setRows([]);
        setCursor(null);
        shownQuery.current = ""; // the next try starts from the loading state, not from "no plans"
        setError(errorMessage(err, "Change Plans could not be loaded."));
      })
      .finally(() => {
        if (current === request.current) setLoading(false);
      });
  }, [mode, filter, projectId, reloadKey, load, attempt]);

  async function loadMore() {
    if (!cursor || loadingMore) return;
    await loadMorePlans(props, filter, cursor, request, { setRows, setCursor, setLoadingMore, setError });
  }

  const retry = () => setAttempt((value) => value + 1);
  return { rows, counts, cursor, loading, loadingMore, error, loadMore, retry };
}

// Change Plans and Plan reviews: a list of real plans, loaded on its own so it never waits
// for the Work Item, workflow or configuration loads of the rest of the Work area.
export function WorkPlanList(props: WorkPlanListProps) {
  const { mode, selectedPlanId, onOpenPlan, onOpenWorkItems } = props;
  const locale = useLocale();
  const [filter, setFilter] = useState<WorkPlanListFilter>(DEFAULT_PLAN_LIST_FILTER);
  const { rows: loaded, counts, cursor, loading, loadingMore, error, loadMore, retry } = useWorkPlanRows(props, filter);
  // Which plan waits longest is only known once the whole queue is loaded.
  const wholeQueue = mode === "reviews" && !cursor;
  const rows = wholeQueue ? oldestPlansFirst(loaded) : loaded;
  const nextPlanId = wholeQueue ? nextReviewPlanId(rows, selectedPlanId) : null;

  const chooseStatus = (status: string) => setFilter((current) => ({ ...current, status }));
  const toggleSuperseded = () =>
    setFilter((current) => ({
      showSuperseded: !current.showSuperseded,
      status: current.showSuperseded && current.status === "superseded" ? "" : current.status,
    }));

  // No status filters while there is nothing to filter.
  const nothingYet = !loading && !error && planTotal(counts) === 0 && filter.status === "" && !filter.showSuperseded;

  return (
    <div className="work-plan-list">
      {mode === "reviews" ? (
        <p className="work-plan-list__summary" data-testid="plan-review-demand">
          {loading || error ? "" : planDemandText(locale, counts)}
        </p>
      ) : nothingYet ? null : (
        <WorkPlanStatusFilter counts={counts} filter={filter} chooseStatus={chooseStatus}
          toggleSuperseded={toggleSuperseded} />
      )}

      {error ? (
        <div className="work-plan-list__failure">
          <div className="work-area__error" role="alert">{planProblemText(locale, error)}</div>
          <button type="button" className="work-area__button" onClick={retry}>{text(locale, "Try again", "Erneut versuchen")}</button>
        </div>
      ) : null}
      {loading ? <LoadingState label={text(locale, "plans", "Pläne")} onRetry={retry} /> : null}

      {!loading && !error && rows.length === 0 ? (
        <WorkPlansEmpty mode={mode} filter={filter} onOpenWorkItems={onOpenWorkItems} />
      ) : null}

      {!loading && rows.length > 0 ? (
        <WorkPlanTable rows={rows} selectedPlanId={selectedPlanId} nextPlanId={nextPlanId} onOpenPlan={onOpenPlan} />
      ) : null}
      {!loading && cursor ? <MorePlans mode={mode} loadingMore={loadingMore} loadMore={loadMore} /> : null}
    </div>
  );
}

function WorkPlansEmpty({ mode, filter, onOpenWorkItems }: {
  mode: WorkPlanListMode; filter: WorkPlanListFilter; onOpenWorkItems?: () => void;
}) {
  const locale = useLocale();
  const empty = planEmptyText(locale, mode, filter);
  return (
    <div className="work-empty">
      <div className="work-empty__eyebrow">
        {mode === "reviews" ? text(locale, "Waiting for review", "Wartet auf Prüfung") : text(locale, "Plans", "Pläne")}
      </div>
      <h2>{empty.title}</h2>
      <p>{empty.body}</p>
      {empty.openWorkItems && onOpenWorkItems ? (
        <button type="button" className="work-area__button work-area__button--primary" onClick={onOpenWorkItems}>
          {text(locale, "Open work items", "Vorgänge öffnen")}
        </button>
      ) : null}
    </div>
  );
}

function MorePlans({ mode, loadingMore, loadMore }: {
  mode: WorkPlanListMode; loadingMore: boolean; loadMore: () => Promise<void>;
}) {
  const locale = useLocale();
  return (
    <>
      {mode === "reviews" ? (
        <p className="work-plan-list__summary">
          {text(locale, "Load the whole queue to see the longest waiting plan first.",
            "Laden Sie die ganze Warteschlange, um den am längsten wartenden Plan zuerst zu sehen.")}
        </p>
      ) : null}
      <button type="button" className="work-area__button work-plan-list__more" disabled={loadingMore}
        onClick={() => void loadMore()}>
        {loadingMore ? text(locale, "Loading…", "Wird geladen…") : text(locale, "Load more", "Mehr laden")}
      </button>
    </>
  );
}

function WorkPlanStatusFilter({ counts, filter, chooseStatus, toggleSuperseded }: {
  counts: Record<string, number>;
  filter: WorkPlanListFilter;
  chooseStatus: (status: string) => void;
  toggleSuperseded: () => void;
}) {
  const locale = useLocale();
  return (
    <div className="work-plan-list__toolbar" role="group"
      aria-label={text(locale, "Filter Change Plans by status", "Änderungspläne nach Status filtern")}>
      <button type="button" className={`work-area__button ${filter.status === "" ? "is-active" : ""}`}
        aria-pressed={filter.status === ""} onClick={() => chooseStatus("")}>
        {text(locale, "All", "Alle")} · {planTotal(counts)}
      </button>
      {planStatusChips(counts).map((chip) => (
        <button key={chip.status} type="button"
          className={`work-area__button ${filter.status === chip.status ? "is-active" : ""}`}
          aria-pressed={filter.status === chip.status} onClick={() => chooseStatus(chip.status)}>
          {planStatusText(locale, chip.status)} · {chip.count}
        </button>
      ))}
      <label className="work-plan-list__history">
        <input type="checkbox" checked={filter.showSuperseded} onChange={toggleSuperseded} />
        <span>{text(locale, "Show superseded versions", "Ersetzte Versionen zeigen")}</span>
      </label>
    </div>
  );
}
