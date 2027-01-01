// Loads one workflow run for the phone and polls it while it is not finished.
import { useCallback, useEffect, useRef, useState } from "react";
import type { WorkflowRun } from "../features/workflowRun/workflowRunTypes";
import { loadRun } from "./mobileApi";
import { type MobileError } from "./mobileSession";
import { isFinished } from "./mobileRuns";
import { useRefreshEvent } from "./pullToRefresh";

const POLL_MS = 5000;

export type RunPayload = WorkflowRun & { project_id?: string; sessions?: unknown; responsible?: unknown; created_at?: string };

export function useRunPage(runId: string) {
  const [run, setRun] = useState<RunPayload | null>(null);
  const [error, setError] = useState("");
  const [sent, setSent] = useState("");
  const [refused, setRefused] = useState(false);

  // Requests are numbered as they start; a response older than what is on screen is ignored. Comparing with the last
  // applied one (not the last started) lets slow responses through when each takes longer than the poll interval.
  const started = useRef(0);
  const applied = useRef(0);

  const refresh = useCallback(async () => {
    started.current += 1;
    const request = started.current;
    try {
      const next = (await loadRun(runId)).run as RunPayload;
      if (request <= applied.current) return;
      applied.current = request;
      setRun(next);
      setError("");
    } catch (reason) {
      if (request <= applied.current) return;
      applied.current = request;
      const status = (reason as MobileError | null)?.status;
      const denied = status === 401 || status === 403 || status === 404;
      if (denied) {
        setRun(null);
        setSent("");
      }
      setRefused(denied);
      setError(denied ? "This run is not there or not yours to see." : "The run could not be loaded.");
    }
  }, [runId]);
  useRefreshEvent(refresh);
  // Another run: whatever is still on its way belongs to the previous one.
  useEffect(() => () => {
    applied.current = started.current;
  }, [runId]);
  const finished = run ? isFinished(run.status) : false;
  useEffect(() => {
    void refresh();
    if (finished) return;
    const timer = window.setInterval(() => !document.hidden && void refresh(), POLL_MS);
    return () => window.clearInterval(timer);
  }, [refresh, finished]);

  const acted = (next: WorkflowRun) => {
    // Every request started before this answer may still carry the answered decision.
    applied.current = started.current;
    setRun(next as RunPayload);
    setError("");
    setSent("Sent. The run goes on with your answer.");
    window.scrollTo({ top: 0, behavior: "smooth" });
  };
  return { run, error, sent, finished, acted, retry: refused ? undefined : refresh };
}
