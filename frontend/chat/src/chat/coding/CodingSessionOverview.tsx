import type { CodingSessionDetailData, CodingSessionSummary } from "./codingTypes";
import { latestByVersion } from "./codingSessionValues";
import { RuntimeObservabilitySummary } from "./CodingRuntimeObservability";
import { text, useLocale } from "../../i18n/index";
import { detailText } from "./codingDetailGerman";
import { blockerCounterText, nextActionText, reviewText, validationText } from "./codingDetailText";
import { phaseTitle } from "./codingSessionFilters";
import { CodingContextBudgetEvidence } from "./CodingProcessEvidence";
import { sessionEnded } from "./codingSessionSteps";
import { CodingTime } from "./CodingTime";
import { CompactJson, ExternalEvidenceLink, ExternalLinkList, KeyValue } from "./codingDetailParts";
import {
  branchLinkEntries,
  compactUrlLabel,
  contextBudgetRecord,
  phaseLabel,
  repositoryLinkEntries,
  sprintLabel,
} from "./codingDetailValues";

// What the session does next, in one sentence, with the work review verdict and its Retry. It stays above
// the steps, so a person sees the next step without opening anything; the counters live in Details.
// An ended session shows its outcome instead: no current action, and no work review line without a plan to review.
export function CodingSessionCockpit({ session, onRetryReview }: { session: CodingSessionSummary; onRetryReview?: () => void }) {
  const locale = useLocale();
  const retryable = session.review.status === "unavailable" && session.review.cause !== "refreshing";
  const ended = sessionEnded(session);
  const reviewLine = !ended || Boolean(session.latestPlanStatus);
  return (
    <section className="coding-cockpit">
      <div className="coding-cockpit__primary">
        <div className="work-area__eyebrow">{detailText(locale, ended ? "Outcome" : "Current action")}</div>
        <h3>{nextActionText(locale, session.nextAction)}</h3>
        {/* The work review verdict as one full-width line; the side keeps the quantitative metrics. */}
        {reviewLine ? (
          <p role={retryable ? "status" : undefined}>
            {reviewText(locale, session.review)}
            {retryable && onRetryReview ? (
              <>
                {" "}
                <button type="button" className="work-area__button" onClick={onRetryReview}>{detailText(locale, "Retry")}</button>
              </>
            ) : null}
          </p>
        ) : null}
      </div>
    </section>
  );
}

// The session's counters.
export function CodingSessionCounters({ session }: { session: CodingSessionSummary }) {
  const locale = useLocale();
  return (
    <div className="coding-detail__counters" aria-label={detailText(locale, "Session counters")}>
      <KeyValue label="Phase" value={locale === "de" ? phaseTitle(session.phase, locale) : phaseLabel(session.phase)} />
      <KeyValue label={locale === "de" ? "Hindernisse" : "Blockers"} value={blockerCounterText(locale, session.blockerCount, session.review)} />
      <KeyValue label={locale === "de" ? "Erfasste Belege" : "Recorded evidence"} value={String(session.recordedEvidenceCount)} />
      <KeyValue label="Repository" value={session.repositories[0] || detailText(locale, "Not planned yet")} />
      <KeyValue label="Pull requests" value={String(session.pullRequests.length)} />
      <KeyValue label={locale === "de" ? "Validierung" : "Validation"} value={validationText(locale, session.validation)} />
      <KeyValue label={locale === "de" ? "Aufgabenprüfung" : "Work review"} value={reviewText(locale, session.review)} />
    </div>
  );
}

// The session's facts for its Details section: the runtime record,
// the prompt budget and the work item's fields. The steps above carry the progress.
export function CodingSessionFacts({
  session,
  sourceFields,
  detail,
  latestPlan,
}: {
  session: CodingSessionSummary;
  sourceFields: Record<string, unknown> | null;
  detail: CodingSessionDetailData | null;
  latestPlan: ReturnType<typeof latestByVersion>;
}) {
  const locale = useLocale();
  const repositoryLinks = repositoryLinkEntries(session, latestPlan);
  const branchLinks = branchLinkEntries(session, detail, latestPlan);
  const pullRequestLinks = session.pullRequests.map((url) => ({ label: compactUrlLabel(url), href: url }));
  const contextBudget = contextBudgetRecord(detail);
  return (
    <div className="coding-detail__stack">
      <CodingSessionCounters session={session} />
      <KeyValue label={locale === "de" ? "Beschreibung" : "Description"} value={session.workItem.description || detailText(locale, "No description imported from the source task.")} />
      {contextBudget ? (
        <KeyValue label={locale === "de" ? "Prompt-Budget" : "Prompt budget"} value={`${String(contextBudget.estimated_prompt_tokens ?? "-")} ${text(locale, "est. tokens", "Tokens (geschätzt)")}`} />
      ) : null}
      <RuntimeObservabilitySummary observability={detail?.observability || null} />
      {contextBudget ? <CodingContextBudgetEvidence budget={contextBudget} /> : null}
      <div className="coding-detail__grid">
        <KeyValue
          label={locale === "de" ? "Aufgabe" : "Work Item"}
          value={<ExternalEvidenceLink href={session.workItem.source_url} label={session.sourceKey} />}
        />
        <KeyValue label={locale === "de" ? "Quellstatus" : "Source status"} value={session.workItem.source_status || "-"} />
        <KeyValue label={locale === "de" ? "Aufgabenstatus" : "Work state"} value={session.workItem.work_state || "-"} />
        <KeyValue label={locale === "de" ? "Zuständig" : "Assignee"} value={session.workItem.assignee || detailText(locale, "Unassigned")} />
        <KeyValue label="Repositories" value={<ExternalLinkList links={repositoryLinks} emptyText={locale === "de" ? "Nicht geplant" : "Not planned"} />} />
        <KeyValue label={locale === "de" ? "Geplante Branches" : "Planned branches"} value={<ExternalLinkList links={branchLinks} emptyText={locale === "de" ? "Nicht geplant" : "Not planned"} />} />
        <KeyValue label="Pull requests" value={<ExternalLinkList links={pullRequestLinks} emptyText={locale === "de" ? "Kein Pull Request verknüpft" : "No PR linked"} />} />
        <KeyValue label={locale === "de" ? "Letzte Aktualisierung" : "Last update"} value={<CodingTime value={session.updatedAt} fallback="-" />} />
        <KeyValue label="Release" value={(session.workItem.fix_versions || []).join(", ") || "-"} />
        <KeyValue label="Sprint" value={sprintLabel(session.workItem.sprint)} />
        <KeyValue label={locale === "de" ? "Schlagwörter" : "Labels"} value={(session.workItem.labels || []).join(", ") || "-"} />
      </div>
      <div className="coding-detail__wide">
        <h3>{detailText(locale, "Task evidence")}</h3>
        <CompactJson
          value={{
            acceptance_criteria: sourceFields?.acceptance_criteria,
            source_url: session.workItem.source_url,
            automation: session.workItem.automation_eligibility,
          }}
        />
      </div>
    </div>
  );
}
