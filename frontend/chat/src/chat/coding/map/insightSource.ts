// Where a lead's reference points: a work item of this Workspace, or else an issue on github.com. Anything else is no source.
import { keyOf } from "../changes/reviewScope";
import type { ChangeInsight, RationaleExcerpt } from "./api";

export type GitHubIssue = { url: string; name: string };

// Only the canonical form: no credentials, port, query, fragment, encoding or other host can match.
const ISSUE_URL = /^https:\/\/github\.com\/([A-Za-z0-9][A-Za-z0-9_-]{0,38})\/([A-Za-z0-9._-]{1,100})\/issues\/([1-9][0-9]{0,9})$/;

/** The issue behind a lead, or null when a work item is linked or the address is not canonical. */
export function githubIssue(item: ChangeInsight): GitHubIssue | null {
  const { source_url: url, ticket, work_item_id: workItem, work_item_title: title } = item;
  if (workItem || typeof url !== "string" || typeof ticket !== "string" || !ticket.trim() || typeof (title ?? "") !== "string") return null;
  const [, owner, repo, number] = ISSUE_URL.exec(url) ?? [];
  return !owner || repo === "." || repo === ".." ? null : { url, name: `${owner}/${repo}#${number}` };
}

/** Leads with the same key name the same work item or issue. Without a known source there is no key. */
export function sourceKey(item: ChangeInsight): string | null {
  if (item.work_item_id) return `work:${item.work_item_id}`;
  const issue = githubIssue(item);
  // GitHub ignores the case of owner and repository names.
  return issue && `github:${issue.url.toLowerCase()}`;
}

/** A linked work item replaces the remote source. A refused address takes its title and quotes with it. */
export function readSource(item: ChangeInsight): { item: ChangeInsight; refused: boolean } {
  const { source_url: url, ...rest } = item;
  if (url === undefined || url === null || rest.work_item_id) return { item: rest, refused: false };
  if (githubIssue(item)) return { item, refused: false };
  return { item: { ...rest, work_item_title: undefined, rationale: undefined }, refused: true };
}

const factKey = (item: ChangeInsight) => JSON.stringify([keyOf(item), item.kind, item.code, item.related_repository,
  item.related_path, item.commit, item.ticket, item.subject, item.count]);

/** Repeated leads of several answers become one. A known source and every quote are kept; other references stay apart. */
export function mergeInsights(items: ChangeInsight[]): ChangeInsight[] {
  const facts = new Map<string, ChangeInsight[]>();
  for (const item of items) {
    const key = factKey(item);
    const rows = facts.get(key) ?? [];
    facts.set(key, rows);
    const source = sourceKey(item);
    const index = rows.findIndex((row) => {
      const known = sourceKey(row);
      return known === source || known === null || source === null;
    });
    if (index < 0) rows.push(item);
    else rows[index] = combined(rows[index], item);
  }
  return [...facts.values()].flat();
}

function combined(first: ChangeInsight, second: ChangeInsight): ChangeInsight {
  const [main, other] = sourceKey(first) === null && sourceKey(second) !== null ? [second, first] : [first, second];
  const title = main.work_item_title || (sourceKey(main) === sourceKey(other) ? other.work_item_title : undefined);
  const rationale = uniqueExcerpts([...main.rationale ?? [], ...other.rationale ?? []]);
  return { ...main, ...(title ? { work_item_title: title } : {}), ...(rationale.length ? { rationale } : {}) };
}

export const uniqueExcerpts = (excerpts: RationaleExcerpt[]) =>
  [...new Map(excerpts.map((item) => [JSON.stringify([item.kind, item.line, item.quote]), item])).values()];
