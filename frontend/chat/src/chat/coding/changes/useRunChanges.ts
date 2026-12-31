// The state of the change view: the Work item's runs, the chosen run's repositories, and their change.
import { useEffect, useRef, useState } from "react";

import {
  ANY_REVISION, defaultRepositoryIds, MAX_REPOSITORIES, readChanges, readFailure, readRepositories, readRuns, type ReadFailure, type RunList,
} from "./changeReads";
import type { ChangeView, RunRepositories } from "./types";

export type Loaded<T> =
  | { state: "idle" }
  | { state: "loading" }
  | { state: "failed"; failure: ReadFailure }
  | { state: "ready"; value: T };

/** Whether the shown change is still the current one, as far as it was checked. */
export type Freshness = "unchecked" | "checking" | "current" | "stale" | "failed";

export type RunChanges = {
  runs: Loaded<RunList>;
  retryRuns: () => void;
  runId: string | null;
  selectRun: (runId: string) => void;
  repositories: Loaded<RunRepositories>;
  retryRepositories: () => void;
  repositoryIds: string[];
  toggleRepository: (repositoryId: string) => void;
  view: Loaded<ChangeView>;
  reload: () => void;
  freshness: Freshness;
  checkFreshness: () => void;
};

// One read at a time per key; an answer for an earlier key is neither shown nor kept.
function useRead<T>(key: string | null, read: (signal: AbortSignal) => Promise<T>): [Loaded<T>, () => void] {
  const [result, setResult] = useState<{ key: string; loaded: Loaded<T> } | null>(null);
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    if (key === null) {
      setResult(null);
      return undefined;
    }
    const controller = new AbortController();
    const settle = (loaded: Loaded<T>) => {
      if (!controller.signal.aborted) setResult({ key, loaded });
    };
    settle({ state: "loading" });
    read(controller.signal).then(
      (value) => settle({ state: "ready", value }),
      (error: unknown) => settle({ state: "failed", failure: readFailure(error) }),
    );
    return () => controller.abort();
  }, [key, attempt]); // eslint-disable-line react-hooks/exhaustive-deps -- `key` names everything `read` depends on
  const retry = () => setAttempt((value) => value + 1);
  if (key === null) return [{ state: "idle" }, retry];
  return [result?.key === key ? result.loaded : { state: "loading" }, retry];
}

// Asks the server whether the shown revision is still current. The shown change stays: a reviewer loads a newer one.
function useFreshness(runId: string | null, repositoryIds: string[], view: Loaded<ChangeView>): [Freshness, () => void] {
  const revision = view.state === "ready" ? view.value.revision : null;
  const [result, setResult] = useState<{ view: ChangeView; freshness: Freshness } | null>(null);
  const running = useRef<AbortController | null>(null);
  useEffect(() => () => running.current?.abort(), [runId, revision]);

  function check() {
    if (view.state !== "ready" || !runId) return;
    const shown = view.value;
    running.current?.abort();
    const controller = new AbortController();
    running.current = controller;
    const settle = (freshness: Freshness) => {
      if (!controller.signal.aborted) setResult({ view: shown, freshness });
    };
    settle("checking");
    readChanges(runId, repositoryIds, shown.revision, controller.signal).then(
      (answer) => settle(answer.revision === shown.revision ? "current" : "stale"),
      (error: unknown) => settle(["stale", "repository_unavailable"].includes(readFailure(error)) ? "stale" : "failed"),
    );
  }
  const shown = view.state === "ready" && result?.view === view.value ? result.freshness : "unchecked";
  return [shown, check];
}

export function useRunChanges(workItemId: string): RunChanges {
  const [chosenRun, setChosenRun] = useState<string | null>(null);
  const [chosen, setChosen] = useState<{ runId: string; ids: string[] } | null>(null);

  const [runs, retryRuns] = useRead(workItemId, (signal) => readRuns(workItemId, signal));
  const listed = runs.state === "ready" ? runs.value.runs : [];
  // Only a run the server listed for this Work item is ever asked for.
  const runId = (listed.find((run) => run.id === chosenRun) ?? listed[0])?.id ?? null;

  const [repositories, retryRepositories] = useRead(runId, (signal) => readRepositories(runId ?? "", signal));
  const offered = repositories.state === "ready" ? repositories.value.repositories.map((entry) => entry.repository_id) : [];
  const defaults = repositories.state === "ready" ? defaultRepositoryIds(repositories.value) : [];
  const wanted = chosen && chosen.runId === runId ? chosen.ids : defaults;
  // In the offered order: the revision depends on the order of the ids.
  const repositoryIds = offered.filter((id) => wanted.includes(id));

  const viewKey = runId && repositoryIds.length ? JSON.stringify([runId, repositoryIds]) : null;
  const [view] = useRead(viewKey, (signal) => readChanges(runId ?? "", repositoryIds, ANY_REVISION, signal));
  const [checked, checkFreshness] = useFreshness(runId, repositoryIds, view);
  const offerChanged = view.state === "ready" && view.value.repository_count !== undefined
    && view.value.repository_count !== offered.length;
  const freshness = offerChanged ? "stale" : checked;

  const toggleRepository = (id: string) => {
    if (!runId) return;
    const ids = repositoryIds.includes(id) ? repositoryIds.filter((entry) => entry !== id) : [...repositoryIds, id];
    if (ids.length <= MAX_REPOSITORIES) setChosen({ runId, ids });
  };

  return { runs, retryRuns, runId, selectRun: setChosenRun, repositories, retryRepositories, repositoryIds, toggleRepository,
    view, reload: retryRepositories, freshness, checkFreshness };
}
