import { useCallback, useEffect, useState } from "react";
import { useLocale } from "../../../i18n/index";
import { EmptyLine } from "../../../layout/EmptyLine";
import { FEEDBACK_ASPECTS, feedbackApi } from "./feedbackApi";
import type { AnswerFeedbackItem, AnswerFeedbackSummary, FeedbackAspect, FeedbackFilters, FeedbackRating } from "./feedbackApi";
import { feedbackCopy } from "./KnowledgeFeedbackCopy";
import { FeedbackSummary, FeedbackTable } from "./KnowledgeFeedbackTables";
import { KnowledgeNotice } from "./KnowledgeNotice";
import { VerificationSection } from "./verification/VerificationQueue";
import "./knowledge-packages.css";

const NO_FILTERS: FeedbackFilters = { rating: "", aspect: "", workflowKey: "" };
const hasFilter = (filters: FeedbackFilters) => Boolean(filters.rating || filters.aspect || filters.workflowKey);

// The learning surface of answer feedback (admin or owner only): whether answers were good or bad,
// what people liked and did not like, per workflow and aspect. Each row links to its session.
export function KnowledgeFeedbackPanel({ workspaceId }: { workspaceId: string }) {
  const copy = feedbackCopy(useLocale());
  const [filters, setFilters] = useState<FeedbackFilters>(NO_FILTERS);
  const [items, setItems] = useState<AnswerFeedbackItem[] | null>(null);
  const [summary, setSummary] = useState<AnswerFeedbackSummary | null>(null);
  const [workflows, setWorkflows] = useState<string[]>([]);
  const [itemsFiltered, setItemsFiltered] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const [list, counts] = await Promise.all([
        feedbackApi.list(workspaceId, filters),
        feedbackApi.summary(workspaceId, filters),
      ]);
      setItems(list.items);
      setItemsFiltered(hasFilter(filters));
      setSummary(counts);
      setWorkflows((known) => Array.from(new Set([
        ...known,
        ...counts.by_workflow.map((entry) => entry.workflow_key).filter((key): key is string => Boolean(key)),
      ])).sort());
      setProblem(null);
    } catch (err) {
      setProblem(err instanceof Error ? err.message : String(err));
    }
  }, [workspaceId, filters]);

  useEffect(() => {
    void load();
  }, [load]);

  // Until the unfiltered answer arrives the filter bar stays, so a cleared select keeps the focus.
  const filtered = itemsFiltered || hasFilter(filters);
  const untouched = items?.length === 0 && !filtered;
  const refresh = () => void load();
  return (
    <div className="admin-panel__stack knowledge-page">
      <p className="knowledge-page__text">{copy.intro}</p>
      <VerificationSection key={workspaceId} workspaceId={workspaceId} />
      {untouched ? null : <FeedbackFilterBar filters={filters} workflows={workflows} onFilters={setFilters} onRefresh={refresh} />}
      {problem ? <KnowledgeNotice notice={{ error: true, text: problem }} /> : null}
      {!items && !problem ? <p className="admin-panel__hint" role="status">{copy.loading}</p> : null}

      {summary && items?.length ? <FeedbackSummary summary={summary} /> : null}
      {items?.length ? <FeedbackTable items={items} /> : null}
      {items?.length === 0 ? (
        <EmptyLine text={filtered ? copy.emptyFiltered : copy.empty} testId="feedback-empty"
          action={filtered ? { label: copy.clear, onClick: () => setFilters(NO_FILTERS) } : { label: copy.refresh, onClick: refresh }} />
      ) : null}
    </div>
  );
}

function FeedbackFilterBar({ filters, workflows, onFilters, onRefresh }: {
  filters: FeedbackFilters;
  workflows: string[];
  onFilters: (next: FeedbackFilters) => void;
  onRefresh: () => void;
}) {
  const copy = feedbackCopy(useLocale());
  return (
    <div className="knowledge-page__filters">
      <label className="admin-panel__field"><span>{copy.rating}</span>
        <select className="admin-panel__input" value={filters.rating}
          onChange={(event) => onFilters({ ...filters, rating: event.target.value as FeedbackRating | "" })}>
          <option value="">{copy.allRatings}</option>
          <option value="good">{copy.good}</option>
          <option value="bad">{copy.bad}</option>
        </select>
      </label>
      <label className="admin-panel__field"><span>{copy.aspectLabel}</span>
        <select className="admin-panel__input" value={filters.aspect}
          onChange={(event) => onFilters({ ...filters, aspect: event.target.value as FeedbackAspect | "" })}>
          <option value="">{copy.allAspects}</option>
          {FEEDBACK_ASPECTS.map((aspect) => <option key={aspect} value={aspect}>{copy.aspect(aspect)}</option>)}
        </select>
      </label>
      <label className="admin-panel__field"><span>{copy.workflow}</span>
        <select className="admin-panel__input" value={filters.workflowKey}
          onChange={(event) => onFilters({ ...filters, workflowKey: event.target.value })}>
          <option value="">{copy.allWorkflows}</option>
          {workflows.map((key) => <option key={key} value={key}>{key}</option>)}
        </select>
      </label>
      <button type="button" className="admin-panel__action-btn" onClick={onRefresh}>{copy.refresh}</button>
    </div>
  );
}
