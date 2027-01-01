import { useEffect, useState } from "react";

import { readJson } from "../../features/api/chatApiClient";
import { workRunsPath, type WorkRunRow } from "./workRunsModel";

const LOAD_PROBLEM = "The runs could not be loaded.";

// Runs and errors belong to the Workspace they were read for: a switch never shows the previous one's.
export function useWorkRuns(projectId: string | null | undefined, reloadKey: string | number | undefined) {
  const scope = projectId ?? "";
  const [loaded, setLoaded] = useState<{ scope: string; runs: WorkRunRow[] } | null>(null);
  const [failure, setFailure] = useState<{ scope: string; message: string } | null>(null);
  const [busy, setBusy] = useState(true);
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    let cancelled = false;
    setBusy(true);
    void readJson<{ runs?: WorkRunRow[] }>(workRunsPath(scope))
      .then((payload) => {
        if (cancelled) return;
        if (!Array.isArray(payload?.runs)) throw new Error(LOAD_PROBLEM);
        setLoaded({ scope, runs: payload.runs });
        setFailure(null);
        setBusy(false);
      })
      .catch((reason: unknown) => {
        if (cancelled) return;
        setFailure({ scope, message: (reason instanceof Error && reason.message) || LOAD_PROBLEM });
        setBusy(false);
      });
    return () => {
      cancelled = true;
    };
  }, [scope, reloadKey, attempt]);

  return {
    runs: loaded?.scope === scope ? loaded.runs : null,
    error: failure?.scope === scope ? failure.message : "",
    busy,
    retry: () => setAttempt((value) => value + 1),
  };
}
