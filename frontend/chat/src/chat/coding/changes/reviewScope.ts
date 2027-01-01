import type { CodeLocation, WorkspaceImpact } from "../map/api";
import type { ChangeView } from "./types";

type Location = CodeLocation;
export const keyOf = (item: Location) => JSON.stringify([item.repository, item.revision, item.path]);

/** No known commit means no sides. Deletions and files without a head commit have no after side. */
export type VisibleFile = { repository: string; path: string; sides: CodeLocation[]; after: CodeLocation | null };

/** `otherRepositories` counts readable repositories of the run that are not part of the displayed change. */
export type WholeChange = { revision: string; files: VisibleFile[]; otherRepositories: number };

function visibleFiles(view: ChangeView | null): VisibleFile[] {
  return (view?.checkouts ?? []).filter((checkout) => checkout.state === "available").flatMap((checkout) => {
    const repository = checkout.repository_id;
    return checkout.files.flatMap((file) => {
      const path = file.new_path || file.old_path;
      if (file.withheld || !path) return [];
      const sides: CodeLocation[] = [];
      if (checkout.base && file.old_path) sides.push({ repository, revision: checkout.base, path: file.old_path });
      const after = checkout.head && file.new_path ? { repository, revision: checkout.head, path: file.new_path } : null;
      if (after) sides.push(after);
      return [{ repository, path, sides, after }];
    });
  });
}

// Compare only against what this review actually displays, including both sides of renames.
export function visibleChanges(view: ChangeView | null) {
  return new Set(visibleFiles(view).flatMap((file) => file.sides.map(keyOf)));
}

export function wholeChange(view: ChangeView | null): WholeChange | undefined {
  if (!view) return undefined;
  const shown = new Set(view.checkouts.map((checkout) => checkout.repository_id)).size;
  return { revision: view.revision, files: visibleFiles(view), otherRepositories: Math.max(0, (view.repository_count ?? 0) - shown) };
}

export function reviewDependencies(impact: WorkspaceImpact, changed: ReadonlySet<string>) {
  const affected = new Set(impact.affected_files.map(keyOf));
  const outside = new Map<string, { id: string; file: Location; distance: number }>();
  for (const item of impact.paths) {
    const key = keyOf(item);
    if (changed.has(key) || !affected.has(key)) continue;
    const previous = outside.get(key);
    if (!previous || previous.distance > item.distance) {
      outside.set(key, { id: item.node_id, file: item, distance: item.distance });
    }
  }
  return [...outside.values()].sort((a, b) =>
    Number(b.file.repository !== impact.repository_id) - Number(a.file.repository !== impact.repository_id)
    || a.distance - b.distance || a.file.path.localeCompare(b.file.path));
}


// A file without an indexed side has no safe key. Its absence must not imply that the diff was empty.
export function incompleteChanges(view: ChangeView | null): boolean {
  return !view || view.complete === false || view.checkouts.some((checkout) =>
    checkout.state !== "available" || checkout.files_truncated || checkout.total_files > checkout.files.length ||
    checkout.files.some((file) => file.withheld || !(file.old_path && checkout.base || file.new_path && checkout.head)));
}
