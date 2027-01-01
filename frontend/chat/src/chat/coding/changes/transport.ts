import { readJson } from "../../../features/api/chatApiClient";
import type { ChangeView, RunRepositories } from "./types";

const change = (runId: string) => "/api/v1/workflow-runs/" + encodeURIComponent(runId) + "/change";

export function listRunRepositories(runId: string, signal: AbortSignal) {
  return readJson<RunRepositories>(change(runId) + "/repositories", { signal, cache: "no-store" });
}

export function getRunChanges(runId: string, repositoryIds: string[], revision: string, signal: AbortSignal) {
  const params = new URLSearchParams();
  if (revision) params.set("expected_revision", revision);
  for (const id of new Set(repositoryIds)) params.append("repository_ids", id);
  return readJson<ChangeView>(change(runId) + "?" + params, { signal, cache: "no-store" });
}
