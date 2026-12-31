import type { ProviderLimits } from "../limitTypes";
import { splitLines, stringifyList } from "../limitTypes";

export function stringifyRepos(value: unknown): string {
  return stringifyList(value, (item) => {
    if (typeof item === "string") return item;
    if (!item || typeof item !== "object") return "";
    const entry = item as Record<string, unknown>;
    const projectKey = String(entry.project_key || entry.project || "").trim();
    const repoSlug = String(entry.repo_slug || entry.slug || "").trim();
    return projectKey && repoSlug ? `${projectKey}/${repoSlug}` : "";
  });
}

function parseRepos(
  value: string,
): Array<{ project_key: string; repo_slug: string; enabled: boolean }> {
  return splitLines(value)
    .map((line) => {
      const [projectKey = "", repoSlug = ""] = line
        .split("/")
        .map((part) => part.trim());
      return projectKey && repoSlug
        ? { project_key: projectKey, repo_slug: repoSlug, enabled: true }
        : null;
    })
    .filter(
      (
        item,
      ): item is {
        project_key: string;
        repo_slug: string;
        enabled: boolean;
      } => Boolean(item),
    );
}


const limits: ProviderLimits = { key: "bitbucket", label: "Bitbucket", fields: {
  bitbucket_allowed_repos: { draftKey: "bitbucketRepos", format: stringifyRepos, parse: parseRepos },
} };

export default limits;
