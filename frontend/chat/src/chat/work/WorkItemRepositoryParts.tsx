import { text, useLocale, type Locale } from "../../i18n/index";
import type { WorkPullRequest } from "./workPullRequestTypes";
import { Badge } from "./WorkAreaViews";
import { ExternalEvidenceLink } from "./WorkItemDetailParts";
import { branchBrowseUrl } from "./workRepositoryImpact";

// The pull requests of a Work item. Its repositories are in RepositoryImpactMap.tsx.

function reviewCounts(locale: Locale, reviewers: number, approvals: number): string {
  return text(locale, `${reviewers} reviewers, ${approvals} approvals`,
    `${reviewers} Reviewer, ${approvals} ${approvals === 1 ? "Freigabe" : "Freigaben"}`);
}

export function PullRequestList({ pullRequests }: { pullRequests: WorkPullRequest[] }) {
  const locale = useLocale();
  if (pullRequests.length === 0) {
    return <p className="work-detail__empty">{text(locale, "No pull request linked yet.", "Noch kein Pull Request verknüpft.")}</p>;
  }
  return (
    <ul className="work-detail__object-list work-detail__pr-list">
      {pullRequests.map((pullRequest) => (
        <li key={pullRequest.id}>
          <div className="work-detail__pr-header">
            <a href={pullRequest.pr_url} target="_blank" rel="noreferrer">
              {pullRequest.repository_slug} {pullRequest.pr_key || `#${pullRequest.pr_id}`}
            </a>
            <Badge value={pullRequest.status} />
            <Badge value={pullRequest.build_status || text(locale, "build not captured", "Build nicht erfasst")} />
          </div>
          <div>
            <BranchReference pullRequest={pullRequest} locale={locale} />
          </div>
          <div>{reviewCounts(locale, pullRequest.reviewers.length, pullRequest.approvals.length)}</div>
          {pullRequest.mismatches.length > 0 ? (
            <div className="work-pr__mismatches">
              {pullRequest.mismatches.map((mismatch) => (
                <span key={`${pullRequest.id}-${mismatch.type}`} className={`work-pr__mismatch is-${mismatch.severity}`}>
                  {mismatch.type.replaceAll("_", " ")}
                </span>
              ))}
            </div>
          ) : null}
        </li>
      ))}
    </ul>
  );
}

function BranchReference({ pullRequest, locale }: { pullRequest: WorkPullRequest; locale: Locale }) {
  const sourceUrl = branchBrowseUrl(pullRequest.repository_url, pullRequest.source_branch);
  const targetUrl = branchBrowseUrl(pullRequest.repository_url, pullRequest.target_branch);
  return (
    <span className="work-detail__link-row">
      <ExternalEvidenceLink href={sourceUrl} label={pullRequest.source_branch || "-"} />
      {pullRequest.target_branch ? <span>{text(locale, "to", "nach")}</span> : null}
      <ExternalEvidenceLink href={targetUrl} label={pullRequest.target_branch || ""} />
    </span>
  );
}
