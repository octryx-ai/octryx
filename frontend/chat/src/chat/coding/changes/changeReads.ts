// The reads behind the change view. Every answer must belong to the Work item, run and repositories that were asked for.
import { readJson } from "../../../features/api/chatApiClient";
import { runsForWorkItemPath } from "../../../features/workflowRun/workflowRunRequests";
import { getRunChanges, listRunRepositories } from "./transport";
import type { ChangeView, RunRepositories } from "./types";

export const MAX_REPOSITORIES = 20;
/** No expected revision: the current change is read, whatever it is. */
export const ANY_REVISION = "";

export type RunOption = { id: string; title: string; updatedAt: string | null; sample: boolean };
export type RunList = { runs: RunOption[]; more: boolean };

type RunListAnswer = {
  runs?: Array<{ id: string; title?: string | null; work_item_id?: string | null; updated_at?: string | null; sample?: boolean }>;
  next_before?: string | null;
};

export type ReadFailure = "run_unavailable" | "repository_unavailable" | "stale" | "mismatch" | "failed";

const FAILURE_OF_CODE: Record<string, ReadFailure> = {
  unknown_run: "run_unavailable",
  unknown_repository: "repository_unavailable",
  change_view_stale: "stale",
  answer_mismatch: "mismatch",
};

export function readFailure(error: unknown): ReadFailure {
  const code = error && typeof error === "object" ? (error as { code?: unknown }).code : null;
  return (typeof code === "string" && FAILURE_OF_CODE[code]) || "failed";
}

function mismatch(): Error {
  return Object.assign(new Error("The answer belongs to another request."), { code: "answer_mismatch" });
}

// Use real workflow runs. A coding pipeline ID belongs to a different record.
export async function readRuns(workItemId: string, signal: AbortSignal): Promise<RunList> {
  const answer = await readJson<RunListAnswer>(runsForWorkItemPath(workItemId), { signal });
  const runs = (answer.runs || []).filter((run) => run.id && run.work_item_id === workItemId);
  return {
    runs: runs.map((run) => ({ id: run.id, title: run.title || run.id, updatedAt: run.updated_at ?? null, sample: Boolean(run.sample) })),
    more: Boolean(answer.next_before),
  };
}

export async function readRepositories(runId: string, signal: AbortSignal): Promise<RunRepositories> {
  const answer = await listRunRepositories(runId, signal);
  if (answer.run_id !== runId) throw mismatch();
  return answer;
}

export async function readChanges(runId: string, repositoryIds: string[], revision: string, signal: AbortSignal): Promise<ChangeView> {
  const answer = await getRunChanges(runId, repositoryIds, revision, signal);
  const received = new Set(answer.checkouts.map((checkout) => checkout.repository_id));
  if (answer.run_id !== runId || received.size !== repositoryIds.length || repositoryIds.some((id) => !received.has(id))) {
    throw mismatch();
  }
  return answer;
}

/** Repositories with a recorded change; without any, all of them, so the server can say why each has none. */
export function defaultRepositoryIds(answer: RunRepositories): string[] {
  const recorded = answer.repositories.filter((entry) => entry.has_change_record);
  return (recorded.length ? recorded : answer.repositories).slice(0, MAX_REPOSITORIES).map((entry) => entry.repository_id);
}
