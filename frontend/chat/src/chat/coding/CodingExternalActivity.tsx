import { useLocale } from "../../i18n/index";
import { detailText } from "./codingDetailGerman";
import { momentText, statusText } from "./codingDetailText";
import type { CodingSessionDetailData, CodingSessionSummary } from "./codingTypes";
import { recordValue } from "./codingSessionValues";
import { CompactJson, EvidenceList } from "./codingDetailParts";
import { arrayValue, stringValue } from "./codingDetailValues";
import { sourceTabLabel } from "../work/incident/workSourceModel";

// External activity of a session (its source item, watcher events, CI/CD findings, PR data), shown in its Details.
export function CodingExternalActivity({
  sourceFields,
  session,
  detail,
}: {
  sourceFields: Record<string, unknown> | null;
  session: CodingSessionSummary;
  detail: CodingSessionDetailData | null;
}) {
  const externalActivity = arrayValue(sourceFields?.external_activity);
  return (
    <div className="coding-detail__stack">
      <EvidenceList title={sourceTabLabel(session.workItem.source_type)} values={[session.workItem.source_url || session.sourceKey]} />
      <ExternalActivityList values={externalActivity} sessionId={session.id} />
      <CicdFindingsList findings={detail?.cicdFindings?.items || []} />
      <EvidenceList
        title="Pull requests"
        values={sourceFields?.pull_requests || session.pullRequests}
        emptyText="No external PR data captured yet."
      />
      <EvidenceList
        title="Execution runs"
        values={sourceFields?.execution_runs || []}
        emptyText="No agent execution run linked yet."
      />
    </div>
  );
}

type Activity = Record<string, unknown>;

export function ExternalActivityList({ values, sessionId }: { values: unknown[]; sessionId: string }) {
  const locale = useLocale();
  return (
    <section className="coding-detail__evidence">
      <h3>{detailText(locale, "External activity")}</h3>
      {values.length === 0 ? (
        <p className="work-detail__empty">{detailText(locale, "No external watcher event linked yet.")}</p>
      ) : null}
      {values.length > 0 ? (
        <ul>
          {values.map((value, index) => {
            const activity = recordValue(value) || {};
            return (
              <ExternalActivityItem
                key={`${activity.event_id || "event"}-${index}`}
                activity={activity}
                sessionId={sessionId}
              />
            );
          })}
        </ul>
      ) : null}
    </section>
  );
}

function activityTitle(activity: Activity): string {
  const repository = recordValue(activity.repository) || {};
  const issue = recordValue(activity.issue) || {};
  const page = recordValue(activity.page) || {};
  const document = recordValue(activity.document) || {};
  return [
    stringValue(activity.event_type),
    stringValue(repository.slug) || stringValue(repository.name),
    stringValue(issue.key),
    stringValue(page.title) || stringValue(page.id),
    stringValue(document.key) || stringValue(document.title),
    stringValue(activity.branch),
  ].filter(Boolean).join(" · ");
}

function ExternalActivityItem({ activity, sessionId }: { activity: Activity; sessionId: string }) {
  const locale = useLocale();
  const pullRequest = recordValue(activity.pull_request) || {};
  const resultingActions = arrayValue(activity.resulting_actions);
  return (
    <li>
      <div className="coding-detail__finding">
        <div>
          <strong>{activityTitle(activity) || detailText(locale, "External event")}</strong>
          <small>
            {[
              stringValue(activity.source),
              stringValue(activity.actor),
              momentText(locale, stringValue(activity.received_at)),
              pullRequest.id ? `PR ${String(pullRequest.id)}` : "",
            ].filter(Boolean).join(" · ")}
          </small>
        </div>
        <span className={`work-badge work-badge--${activity.requires_replan ? "attention" : "neutral"}`}>
          {statusText(locale, activity.requires_replan ? "replan" : "linked")}
        </span>
      </div>
      <ActivityReferences activity={activity} />
      <p>{detailText(locale, "Linked session")}: {String(activity.event_id || sessionId)}</p>
      {resultingActions.length > 0 ? (
        <p>{detailText(locale, "Actions")}: {resultingActions.map((entry) => stringValue(entry)).filter(Boolean).join(", ")}</p>
      ) : null}
      <CompactJson
        value={{
          matched_by: activity.matched_by,
          force_push: activity.force_push,
          source_evidence_stale: activity.source_evidence_stale,
          rule_decisions: arrayValue(activity.rule_decisions),
          pull_request: pullRequest,
        }}
      />
    </li>
  );
}

// The comment, person, commit, issue and page the event names.
function ActivityReferences({ activity }: { activity: Activity }) {
  const locale = useLocale();
  const commit = recordValue(activity.commit) || {};
  const comment = recordValue(activity.comment) || {};
  const reviewer = recordValue(activity.reviewer) || {};
  const issue = recordValue(activity.issue) || {};
  const page = recordValue(activity.page) || {};
  const document = recordValue(activity.document) || {};
  return (
    <>
      {comment.text ? <p>{String(comment.text)}</p> : null}
      {reviewer.display_name || reviewer.name ? (
        <p>{detailText(locale, "Reviewer")}: {String(reviewer.display_name || reviewer.name)}</p>
      ) : null}
      {commit.hash ? <p>Commit: {String(commit.hash)}</p> : null}
      {issue.key ? <p>{detailText(locale, "Issue")}: {String(issue.key)}</p> : null}
      {page.title || page.id ? <p>{detailText(locale, "Page")}: {String(page.title || page.id)}</p> : null}
      {document.key ? <p>{detailText(locale, "Knowledge")}: {String(document.key)}</p> : null}
    </>
  );
}

export function CicdFindingsList({
  findings,
}: {
  findings: NonNullable<CodingSessionDetailData["cicdFindings"]>["items"];
}) {
  const locale = useLocale();
  return (
    <section className="coding-detail__evidence">
      <h3>{detailText(locale, "CI/CD findings")}</h3>
      {findings.length === 0 ? <p className="work-detail__empty">{detailText(locale, "No CI/CD finding captured yet.")}</p> : null}
      {findings.length > 0 ? (
        <ul>
          {findings.map((finding) => (
            <li key={finding.id}>
              <div className="coding-detail__finding">
                <div>
                  <strong>{finding.title}</strong>
                  <small>
                    {[
                      finding.job_name,
                      finding.build_number ? `#${finding.build_number}` : "",
                      finding.commit_sha ? `${locale === "de" ? "Commit" : "commit"} ${finding.commit_sha}` : "",
                    ].filter(Boolean).join(" · ")}
                  </small>
                </div>
                <span className={`work-badge work-badge--${finding.status === "stale_ignored" ? "neutral" : finding.event_status === "failed" ? "danger" : "neutral"}`}>
                  {statusText(locale, finding.status === "stale_ignored" ? "stale" : finding.event_status)}
                </span>
              </div>
              {finding.summary ? <p>{finding.summary}</p> : null}
              {finding.stale_reason ? <p className="coding-detail__warning">{finding.stale_reason}</p> : null}
              {finding.build_url ? (
                <a href={finding.build_url} target="_blank" rel="noreferrer">
                  {detailText(locale, "Open CI/CD run")}
                </a>
              ) : null}
              {finding.artifacts.length > 0 || finding.comments.length > 0 ? (
                <CompactJson value={{ artifacts: finding.artifacts, comments: finding.comments }} />
              ) : null}
            </li>
          ))}
        </ul>
      ) : null}
    </section>
  );
}
