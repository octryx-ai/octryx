// Reasons quoted from linked work items or GitHub issues: checked when an answer arrives, then grouped so each source is shown once.
import { keyOf } from "../changes/reviewScope";
import type { ChangeImpact, ChangeInsight, RationaleExcerpt } from "./api";
import { githubIssue, readSource, sourceKey, uniqueExcerpts, type GitHubIssue } from "./insightSource";

const KINDS: readonly unknown[] = ["problem", "cause", "decision"];
const MAX_QUOTE = 480;

export type DocumentedReason = {
  /** The work item, or the address of the issue. */
  id: string; title: string; ticket: string;
  /** Set when the quotes come from GitHub and not from a work item. */
  issue: GitHubIssue | null;
  /** Whether a change at the inspected commit itself names the source. */
  exact: boolean;
  excerpts: RationaleExcerpt[];
  /** The history entries that name the source, those at the inspected commit first. */
  traces: ChangeInsight[];
};

const filled = (value: unknown) => typeof value === "string" && value.trim() !== "";

function isExcerpt(value: unknown): value is RationaleExcerpt {
  if (typeof value !== "object" || value === null) return false;
  const { kind, quote, line } = value as Record<string, unknown>;
  // The service counts characters, not UTF-16 units.
  return KINDS.includes(kind) && typeof quote === "string" && filled(quote) && [...quote].length <= MAX_QUOTE
    && Number.isInteger(line) && (line as number) >= 1;
}

/** Drops sources and excerpts that break the contract and reports the leads as incomplete. The graph result stays valid. */
export function readInsights(part: ChangeImpact): ChangeImpact {
  let broken = false;
  const insights = part.insights?.map((received) => {
    const { item, refused } = readSource(received);
    if (refused) broken = true;
    const { rationale, ...rest } = item as ChangeInsight & { rationale?: unknown };
    if (rationale === undefined || rationale === null) return rest;
    const quotes: unknown[] = Array.isArray(rationale) ? rationale : [rationale];
    const named = item.kind === "history" && filled(item.ticket) && filled(item.work_item_title)
      && (filled(item.work_item_id) || githubIssue(item) !== null);
    const excerpts = named ? quotes.filter(isExcerpt) : [];
    if (excerpts.length < quotes.length) broken = true;
    return excerpts.length ? { ...rest, rationale: excerpts } : rest;
  });
  return broken ? { ...part, insights, insights_unavailable: true } : { ...part, insights };
}

export const isExact = ({ code }: ChangeInsight) => code === "change_at_revision";

/** One entry per work item or issue, those named at the inspected commit first. */
export function documentedReasons(insights: ChangeInsight[]): DocumentedReason[] {
  const groups = new Map<string, ChangeInsight[]>();
  for (const item of insights) {
    const key = sourceKey(item);
    if (item.kind === "history" && key && item.ticket && item.work_item_title) groups.set(key, [...groups.get(key) ?? [], item]);
  }
  return [...groups.values()].filter((items) => items.some((item) => item.rationale?.length)).map((items) => {
    const traces = unique(items, (item) => JSON.stringify([keyOf(item), item.code, item.commit]))
      .sort((a, b) => Number(isExact(b)) - Number(isExact(a)));
    const [first] = traces;
    const issue = githubIssue(first);
    return {
      id: first.work_item_id || issue?.url || "", issue, title: first.work_item_title ?? "", ticket: first.ticket ?? "",
      exact: isExact(first), traces, excerpts: uniqueExcerpts(items.flatMap((item) => item.rationale ?? [])),
    };
  }).sort((a, b) => Number(b.exact) - Number(a.exact));
}

const unique = <T,>(items: T[], key: (item: T) => string) => [...new Map(items.map((item) => [key(item), item])).values()];
