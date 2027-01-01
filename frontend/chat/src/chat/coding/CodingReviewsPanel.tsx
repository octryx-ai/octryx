import { useCallback, useEffect, useRef, useState, type ReactNode } from "react";

import { text, useLocale, type Locale } from "../../i18n/index";
import { detailText } from "./codingDetailGerman";
import { loadCodingReviewEvents } from "../work/workCodingApi";
import type { WorkChangePlan } from "../work/workChangePlanTypes";
import type { WorkChangeUnit, WorkReviewerRecommendationPayload } from "../work/workPullRequestTypes";
import type { WorkCodingReviewEvent, WorkCodingReviewEventsPayload } from "../work/workCodingReviewTypes";
import { CodingReviewDecisionPanel } from "./CodingReviewDecisionPanel";

type LoadReviewEvents = (workItemId: string) => Promise<WorkCodingReviewEventsPayload>;

// The review events of one Work Item, with their own loading, error and refresh state.
function useReviewEvents(workItemId: string, load: LoadReviewEvents) {
  const [events, setEvents] = useState<WorkCodingReviewEvent[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const request = useRef(0);

  const refresh = useCallback(async () => {
    const current = ++request.current;
    setLoading(true);
    setError(null);
    try {
      const payload = await load(workItemId);
      if (current === request.current) setEvents(payload.items || []);
    } catch (caught) {
      if (current === request.current) {
        const message = caught && typeof caught === "object" && "message" in caught ? (caught as { message?: unknown }).message : null;
        setError(typeof message === "string" && message ? message : "Review decisions could not be loaded.");
      }
    } finally {
      if (current === request.current) setLoading(false);
    }
  }, [workItemId, load]);

  useEffect(() => {
    setEvents([]);
    void refresh();
    return () => {
      // A later item or an unmount makes this load stale.
      request.current += 1;
    };
  }, [refresh]);

  return { events, setEvents, loading, error, refresh };
}

// The Reviews tab: the one place to record a work-review decision (Approve / Request changes
// / Reject), followed by reviewer recommendations and overrides. Review events are loaded here, for
// this Work Item, with their own loading, error and refresh state.
export function CodingReviewsPanel({
  workItemId,
  latestPlan,
  changeUnits,
  reviewerPayload,
  fallbackRecommendations = [],
  load = loadCodingReviewEvents,
  onRecorded,
}: {
  workItemId: string;
  latestPlan: WorkChangePlan | null;
  changeUnits: WorkChangeUnit[];
  reviewerPayload: WorkReviewerRecommendationPayload | null;
  fallbackRecommendations?: unknown[];
  load?: LoadReviewEvents;
  // A saved decision changes the reviewer verdict; the parent re-reads it.
  onRecorded?: (created: WorkCodingReviewEvent) => void;
}) {
  const { events, setEvents, loading, error, refresh } = useReviewEvents(workItemId, load);
  const locale = useLocale();
  const missingSetup = reviewerPayload?.missing_setup || [];

  return (
    <div className="coding-detail__stack" aria-label={detailText(locale, "Reviews")}>
      <WorkReviewStatus loading={loading} error={error} onRetry={() => void refresh()} />
      {!loading && !error ? (
        <CodingReviewDecisionPanel
          workItemId={workItemId}
          latestPlan={latestPlan}
          changeUnits={changeUnits}
          events={events}
          onRecorded={(created) => {
            setEvents((current) => [...current, created]);
            onRecorded?.(created);
          }}
        />
      ) : null}
      {missingSetup.length > 0 ? (
        <p className="coding-detail__warning">{text(locale, "Missing reviewer setup", "Fehlende Prüfer-Einrichtung")}: {missingSetup.join(", ")}</p>
      ) : null}
      <ReviewerSection
        title="Reviewer recommendations"
        entries={reviewerPayload?.recommendations || fallbackRecommendations}
        keyPrefix="recommendation"
        empty="No reviewer recommendation captured yet."
      />
      <ReviewerSection
        title="Reviewer overrides"
        entries={reviewerPayload?.overrides || []}
        keyPrefix="override"
        empty="No reviewer override recorded."
      >
        <p className="work-detail__empty">{detailText(locale, "An override records who should review; it is not an approval.")}</p>
      </ReviewerSection>
    </div>
  );
}

function WorkReviewStatus({ loading, error, onRetry }: { loading: boolean; error: string | null; onRetry: () => void }) {
  const locale = useLocale();
  return (
    <section className="coding-detail__evidence">
      {/* Only the decision here; what a work review is (and is not) lives in help/coding/sessions.md. */}
      <h3>{detailText(locale, "Work review")}</h3>
      {error ? (
        <p className="coding-detail__warning" role="alert">
          {detailText(locale, error)}{" "}
          <button type="button" className="work-area__button" onClick={onRetry}>{detailText(locale, "Retry")}</button>
        </p>
      ) : null}
      {loading ? <p className="work-detail__empty">{detailText(locale, "Loading review decisions…")}</p> : null}
    </section>
  );
}

function ReviewerSection({ title, entries, keyPrefix, empty, children }: {
  title: string;
  entries: unknown[];
  keyPrefix: string;
  empty: string;
  children?: ReactNode;
}) {
  const locale = useLocale();
  return (
    <section className="coding-detail__evidence">
      <h3>{detailText(locale, title)}</h3>
      {children}
      {entries.length === 0 ? <p className="work-detail__empty">{detailText(locale, empty)}</p> : (
        <ul>
          {entries.map((entry, index) => (
            <li key={`${keyPrefix}-${index}`}>{reviewerLine(locale, entry)}</li>
          ))}
        </ul>
      )}
    </section>
  );
}

function reviewerLine(locale: Locale, entry: unknown): string {
  if (typeof entry === "string") return entry;
  const fields = entry && typeof entry === "object" && !Array.isArray(entry) ? (entry as Record<string, unknown>) : {};
  const name = [fields.display_name, fields.selected_reviewer, fields.name].find((value) => typeof value === "string" && value);
  const detail = [fields.reason, fields.rationale].find((value) => typeof value === "string" && value);
  const score = typeof fields.score === "number" ? ` · ${text(locale, "score", "Wert")} ${fields.score}` : "";
  return `${typeof name === "string" ? name : detailText(locale, "Reviewer")}${score}${typeof detail === "string" ? ` · ${detail}` : ""}`;
}
