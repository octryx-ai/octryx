import { useCallback, useEffect, useRef, useState } from "react";

import { failureOf } from "./correctionsApi";
import type { Correction, CorrectionFailure, CorrectionList, CorrectionsApi } from "./correctionsApi";

type Load =
  | { status: "loading" }
  | { status: "failed"; failure: CorrectionFailure }
  | { status: "ready"; data: CorrectionList; content: string };

const ANSWER_CHANGED: CorrectionFailure = { kind: "stale", detail: "" };

/** The corrections of one answer. A changed answer or lost access stops the flow until the person reloads. */
function useCorrectionList(api: CorrectionsApi, content: string) {
  const [load, setLoad] = useState<Load>({ status: "loading" });
  const [stopped, setStopped] = useState<CorrectionFailure | null>(null);
  const [error, setError] = useState<CorrectionFailure | null>(null);
  const run = useRef(0);
  const shownContent = useRef(content);
  shownContent.current = content;

  const reload = useCallback(async () => {
    run.current += 1;
    const mine = run.current;
    const loadedContent = shownContent.current;
    setLoad({ status: "loading" });
    setStopped(null);
    setError(null);
    try {
      const data = await api.list();
      if (run.current === mine) setLoad({ status: "ready", data, content: loadedContent });
    } catch (cause) {
      if (run.current === mine) setLoad({ status: "failed", failure: failureOf(cause) });
    }
  }, [api]);

  // Closing the panel or leaving the chat ends the run, so a late response changes nothing.
  useEffect(() => {
    void reload();
    return () => { run.current += 1; };
  }, [reload]);

  return { run, load, setLoad, stopped, setStopped, error, setError, reload };
}

export function useAnswerCorrections(api: CorrectionsApi, content: string) {
  const { run, load, setLoad, stopped, setStopped, error, setError, reload } = useCorrectionList(api, content);
  const [busy, setBusy] = useState(false);
  const working = useRef(false);

  // One request at a time; null when it failed or its answer is no longer shown.
  const send = async <T,>(work: () => Promise<T>): Promise<T | null> => {
    if (working.current) return null;
    const mine = run.current;
    working.current = true;
    setBusy(true);
    setError(null);
    try {
      const result = await work();
      return run.current === mine ? result : null;
    } catch (cause) {
      if (run.current === mine) {
        const failure = failureOf(cause);
        if (failure.kind === "failed") setError(failure); else setStopped(failure);
      }
      return null;
    } finally {
      working.current = false;
      if (run.current === mine) setBusy(false);
    }
  };

  const keep = (item: Correction) => setLoad((current) => (current.status !== "ready" ? current : {
    ...current,
    data: { ...current.data, items: [...current.data.items.filter(({ id }) => id !== item.id), item] },
  }));

  const loadFailure = load.status === "failed" ? load.failure : null;
  const changed = load.status === "ready" && load.content !== content ? ANSWER_CHANGED : null;
  return {
    data: load.status === "ready" ? load.data : null,
    blocked: stopped ?? loadFailure ?? changed,
    error, busy, reload, send, keep,
    clearError: () => setError(null),
  };
}

type Settled = { key: string; attempt: number; text: string | null; failure: CorrectionFailure | null };

/** The snippet behind one evidence key, read with the person's own access each time it is shown. */
export function useEvidence(api: CorrectionsApi, key: string) {
  const [settled, setSettled] = useState<Settled | null>(null);
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    if (!key) return undefined;
    let current = true;
    api.evidence(key).then(
      (text) => { if (current) setSettled({ key, attempt, text, failure: null }); },
      (cause) => { if (current) setSettled({ key, attempt, text: null, failure: failureOf(cause) }); },
    );
    return () => { current = false; };
  }, [api, key, attempt]);

  const shown = settled && settled.key === key && settled.attempt === attempt ? settled : null;
  return {
    loading: Boolean(key) && !shown,
    text: shown?.text ?? null,
    failure: shown?.failure ?? null,
    retry: () => setAttempt((value) => value + 1),
  };
}

export type EvidenceState = ReturnType<typeof useEvidence>;
