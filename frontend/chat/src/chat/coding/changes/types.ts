// The answers of the workflow run change view, field for field as the server sends them (change-api.md).
// Codes stay open strings: a newer server may send one this client has no words for yet.

export type RunRepository = {
  repository_id: string;
  repository: string;
  has_change_record: boolean;
};

export type RunRepositories = {
  run_id: string;
  /** False: the run has more sub-runs than the server read. */
  complete: boolean;
  repositories: RunRepository[];
};

export type ChangeLine = {
  kind: "added" | "removed" | "context";
  old: number | null;
  new: number | null;
  text: string;
  truncated: boolean;
};

export type ChangeHunk = {
  old_start: number;
  new_start: number;
  heading: string;
  lines: ChangeLine[];
  truncated: boolean;
};

export type ChangeFile = {
  /** Null for an added file, and for a path that is not safe to show. */
  old_path: string | null;
  /** Null for a deleted file, and for a path that is not safe to show. */
  new_path: string | null;
  status: string;
  /** Null: unknown, never zero. */
  additions: number | null;
  deletions: number | null;
  withheld: string | null;
  hunks: ChangeHunk[];
  truncated: boolean;
};

/** One run's change in one repository; sub-runs in the same repository stay separate entries. */
export type ChangeCheckout = {
  repository_id: string;
  repository: string;
  run_id: string;
  /** This checkout alone: it stays the same when other repositories are selected. An older server sends none. */
  revision?: string;
  state: "available" | "unavailable";
  reason: string | null;
  source: "commits" | "device_patch" | null;
  base: string | null;
  head: string | null;
  recorded_head: string | null;
  uncertainties: string[];
  files: ChangeFile[];
  total_files: number;
  files_truncated: boolean;
};

export type ChangeView = {
  run_id: string;
  revision: string;
  complete: boolean;
  /** Number of readable repositories at the instant this view was built, including unselected ones. */
  repository_count: number;
  checkouts: ChangeCheckout[];
};
