// The repositories a Work item changes, with what is still missing for each. Pure: no React.
import { asArray, isHttpUrl, stringifyValue } from "./workItemDetailValues";
import type { WorkChangeUnit, WorkPullRequest } from "./workPullRequestTypes";

export type RepositoryImpactRow = {
  unit: WorkChangeUnit;
  pullRequest: WorkPullRequest | null;
  pullRequestUrl: string | null;
  reviewers: string[];
  gaps: string[];
};

function matchingPullRequest(unit: WorkChangeUnit, pullRequests: WorkPullRequest[]): WorkPullRequest | null {
  return (
    pullRequests.find((pullRequest) => pullRequest.change_unit_id === unit.id) ||
    pullRequests.find(
      (pullRequest) =>
        pullRequest.repository_slug === unit.repository_name ||
        pullRequest.repository_url?.includes(`/repos/${unit.repository_name}/`),
    ) ||
    null
  );
}

export function branchBrowseUrl(repositoryUrl?: string | null, branchName?: string | null): string | null {
  const branch = String(branchName || "").trim();
  const rawUrl = String(repositoryUrl || "").trim();
  if (!branch || !isHttpUrl(rawUrl)) return null;
  const browseUrl = rawUrl.includes("/browse") ? rawUrl : `${rawUrl.replace(/\/$/, "")}/browse`;
  const separator = browseUrl.includes("?") ? "&" : "?";
  return `${browseUrl}${separator}at=${encodeURIComponent(`refs/heads/${branch}`)}`;
}

function reviewerNames(policy: Record<string, unknown>): string[] {
  return ["required_reviewers", "default_reviewers", "owners"]
    .flatMap((key) => asArray(policy[key]).map(stringifyValue))
    .filter((value) => value !== "-");
}

export function repositoryImpactRows(units: WorkChangeUnit[], pullRequests: WorkPullRequest[]): RepositoryImpactRow[] {
  return units.map((unit) => {
    const pullRequest = matchingPullRequest(unit, pullRequests);
    const pullRequestUrl = unit.pr_link || pullRequest?.pr_url || null;
    const reviewers = reviewerNames(unit.reviewer_policy);
    const missing: Array<[string, boolean]> = [
      ["Branch", !unit.branch_name],
      ["Pull request", !pullRequestUrl],
      ["Tests", unit.validation_commands.length === 0],
      ["Reviewers", reviewers.length === 0],
      ["Repository profile", unit.missing_profile_fields.length > 0],
    ];
    return { unit, pullRequest, pullRequestUrl, reviewers, gaps: missing.filter(([, open]) => open).map(([name]) => name) };
  });
}

export function gapCountText(count: number): string {
  if (count === 0) return "No gaps";
  return `${count} ${count === 1 ? "gap" : "gaps"}`;
}
