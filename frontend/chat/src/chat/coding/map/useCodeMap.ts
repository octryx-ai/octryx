import { useCallback, useEffect, useRef, useState } from "react";

import type { ImpactSelection, WorkspaceImpact, WorkspaceSummary } from "./api";
import { inspectImpact, listGraph } from "./transport";

export type ImpactStart = { label: string; selection: ImpactSelection };

export type SummaryState =
  | { phase: "loading" }
  | { phase: "error"; detail: string }
  | { phase: "ready"; summary: WorkspaceSummary };

// `trail` holds the starts that led here, oldest first.
type Asked = { start: ImpactStart; trail: ImpactStart[] };

export type ImpactState =
  | { phase: "idle" }
  | ({ phase: "loading" } & Asked)
  | ({ phase: "error"; detail: string } & Asked)
  | ({ phase: "ready"; impact: WorkspaceImpact; run: number } & Asked);

const errorDetail = (error: unknown) => (error instanceof Error ? error.message : "");

export function useWorkspaceSummary(workspaceId: string) {
  const [state, setState] = useState<SummaryState>({ phase: "loading" });
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    const settle = (next: SummaryState) => { if (!controller.signal.aborted) setState(next); };
    setState({ phase: "loading" });
    listGraph(workspaceId, controller.signal).then(
      (summary) => settle(summary.workspace_id === workspaceId
        ? { phase: "ready", summary } : { phase: "error", detail: "" }),
      (error: unknown) => settle({ phase: "error", detail: errorDetail(error) }),
    );
    return () => controller.abort();
  }, [workspaceId, attempt]);
  const reload = useCallback(() => setAttempt((count) => count + 1), []);
  return { state, reload };
}

/** One impact request at a time. A new request or `clear` removes the shown result at once and aborts the old read. */
export function useWorkspaceImpact(workspaceId: string) {
  const [state, setState] = useState<ImpactState>({ phase: "idle" });
  const active = useRef<AbortController | null>(null);
  const runs = useRef(0);

  const clear = useCallback(() => {
    active.current?.abort();
    active.current = null;
    setState({ phase: "idle" });
  }, []);

  const inspect = useCallback((start: ImpactStart, trail: ImpactStart[] = []) => {
    active.current?.abort();
    const controller = new AbortController();
    active.current = controller;
    runs.current += 1;
    const run = runs.current;
    const settle = (next: ImpactState) => { if (!controller.signal.aborted) setState(next); };
    setState({ phase: "loading", start, trail });
    inspectImpact(workspaceId, start.selection, controller.signal).then(
      (impact) => settle(impact.workspace_id === workspaceId && impact.repository_id === start.selection.repository_id
        && (impact.revision === start.selection.revision
          || (!["ready", "partial", "truncated", "needs_clarification"].includes(impact.status) && !impact.candidates.length))
        ? { phase: "ready", start, trail, impact, run } : { phase: "error", start, trail, detail: "" }),
      (error: unknown) => settle({ phase: "error", start, trail, detail: errorDetail(error) }),
    );
  }, [workspaceId]);

  useEffect(() => () => {
    active.current?.abort();
    active.current = null;
  }, []);

  return { state, inspect, clear };
}
