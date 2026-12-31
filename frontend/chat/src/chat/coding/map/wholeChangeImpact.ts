// Which files of a review are asked about, what the answers say together, and how much of the review they cover.
import { keyOf, type WholeChange } from "../changes/reviewScope";
import type { ChangeImpact, CodeLocation, GraphRepository } from "./api";
import { mergeInsights } from "./insightSource";

/** Displayed changed files, each counted once. Every file that was not analyzed has exactly one reason. */
export type Coverage = {
  files: number; analyzed: number; skipped: number; notIndexed: number; notSelected: number; otherRepositories: number;
};

export type MissingFile = { repository: string; path: string };
/** The files behind the counts of `Coverage`. */
export type Missing = Record<"skipped" | "notIndexed" | "notSelected", MissingFile[]>;

/** Without a `result` the impact is unknown. */
export type WholeImpact = { coverage: Coverage; missing?: Missing; result?: ChangeImpact };

const unique = <T,>(items: T[], key: (item: T) => string) => [...new Map(items.map((item) => [key(item), item])).values()];
const pathKey = ({ repository, path }: MissingFile) => JSON.stringify([repository, path]);
const ordered = (files: CodeLocation[]) => files.map((file) => ({ file, key: keyOf(file) }))
  .sort((left, right) => (left.key < right.key ? -1 : 1)).map(({ file }) => file);

/** The sides of the diff at exactly the indexed commit of a selected repository, without duplicates and in a fixed order. */
export function indexedFiles(whole: WholeChange, selected: string[], repositories: GraphRepository[]): CodeLocation[] {
  const revisions = new Map(repositories
    .filter((repo) => selected.includes(repo.id) && repo.run_id && repo.revision && repo.revision_kind === "commit")
    .map((repo) => [repo.id, repo.revision]));
  const sides = whole.files.flatMap((file) => file.sides).filter((side) => revisions.get(side.repository) === side.revision);
  return ordered(unique(sides, keyOf));
}

/** Prefer indexed files, then unmatched new sides. A deletion has no new revision to look up. */
export function requestedFiles(whole: WholeChange, selected: string[], indexed: CodeLocation[]): CodeLocation[] {
  const exact = new Set(indexed.map(keyOf));
  const taken = new Set(indexed.map(pathKey));
  const historical: CodeLocation[] = [];
  whole.files.forEach(({ repository, sides, after }) => {
    if (!after || !selected.includes(repository) || sides.some((side) => exact.has(keyOf(side))) || taken.has(pathKey(after))) return;
    taken.add(pathKey(after));
    historical.push(after);
  });
  return [...indexed, ...ordered(historical)];
}

// From best to worst. A file changed in several checkouts counts as its worst one.
const OUTCOMES = ["analyzed", "skipped", "notIndexed", "notSelected"] as const;

/** Only `indexed` files can count as analyzed, whatever else was requested. */
export function reviewCoverage(whole: WholeChange, selected: string[], indexed: CodeLocation[], result?: ChangeImpact) {
  const known = new Set(indexed.map(keyOf));
  const analyzed = new Set(result?.analyzed_files.map(keyOf));
  const outcomes = new Map<string, { file: MissingFile; outcome: number }>();
  whole.files.forEach(({ repository, path, sides }) => {
    const keys = sides.map(keyOf).filter((key) => known.has(key));
    const outcome = !selected.includes(repository) ? 3 : !keys.length ? 2 : keys.some((key) => analyzed.has(key)) ? 0 : 1;
    const file = { repository, path };
    const id = pathKey(file);
    outcomes.set(id, { file, outcome: Math.max(outcome, outcomes.get(id)?.outcome ?? 0) });
  });
  const coverage: Coverage = {
    files: outcomes.size, analyzed: 0, skipped: 0, notIndexed: 0, notSelected: 0, otherRepositories: whole.otherRepositories,
  };
  const missing: Missing = { skipped: [], notIndexed: [], notSelected: [] };
  outcomes.forEach(({ file, outcome }) => {
    const name = OUTCOMES[outcome];
    coverage[name] += 1;
    if (name !== "analyzed") missing[name].push(file);
  });
  return { coverage, missing };
}

export const coverageOf = (whole: WholeChange, selected: string[], indexed: CodeLocation[], result?: ChangeImpact): Coverage =>
  reviewCoverage(whole, selected, indexed, result).coverage;

/** The union of all answers with the weakest status. Differing revisions stay visible in `repositories`. */
export function mergeImpacts(workspaceId: string, parts: ChangeImpact[]): ChangeImpact {
  const union = (field: "affected_files" | "test_candidates" | "analyzed_files") => unique(parts.flatMap((part) => part[field]), keyOf);
  const has = (status: ChangeImpact["status"]) => parts.some((part) => part.status === status);
  return {
    workspace_id: workspaceId,
    status: has("truncated") ? "truncated" : has("partial") ? "partial" : "ready",
    repositories: unique(parts.flatMap((part) => part.repositories), (repo) => JSON.stringify([repo.id, repo.revision])),
    affected_files: union("affected_files"),
    test_candidates: union("test_candidates"),
    analyzed_files: union("analyzed_files"),
    limits_reached: [...new Set(parts.flatMap((part) => part.limits_reached))],
    insights: mergeInsights(parts.flatMap((part) => part.insights ?? [])),
    insights_unavailable: parts.some((part) => part.insights_unavailable === true),
  };
}
