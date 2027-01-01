import type { GraphRepository } from "../map/api";
import type { ChangeOrigin } from "./reviewTargets";
import type { WholeChange } from "./reviewScope";
import type { ChangeFile } from "./types";

export type ReviewStart = {
  /** Every displayed file. With it, the system map starts with the impact of the whole change. */
  whole?: WholeChange;
  openMap?: boolean;
  incompleteDiff?: boolean;
  changed?: ReadonlySet<string>;
  repositoryId: string;
  before: { revision: string; path: string } | null;
  after: { revision: string; path: string } | null;
};

export function reviewStart(file: ChangeFile, origin: ChangeOrigin): ReviewStart | null {
  if (file.withheld || !origin.repositoryId) return null;
  const before = origin.base && file.old_path ? { revision: origin.base, path: file.old_path } : null;
  const after = origin.head && file.new_path ? { revision: origin.head, path: file.new_path } : null;
  return before || after ? { repositoryId: origin.repositoryId, before, after } : null;
}

// Never substitute a similarly named repository, an index-run identifier or a different commit.
export function indexedSide(start: ReviewStart, repositories: GraphRepository[]) {
  const item = repositories.find((repo) => repo.id === start.repositoryId);
  if (!item?.run_id || item.revision_kind !== "commit" || !item.revision) return null;
  for (const side of ["after", "before"] as const) {
    const point = start[side];
    if (point && point.revision === item.revision) return { ...point, side, repositoryId: item.id };
  }
  return null;
}
