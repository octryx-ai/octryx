import { useEffect, useState } from "react";

import { readJson } from "../../features/api/chatApiClient";

// `failed`: the last read failed; `value` is then the last good one for this path (or null) and may be out of date.
export type RunResourceState<T> = { value: T | null; failed: boolean };

// The person may no longer see the resource, or it is gone: its last value must not stay on screen.
const REFUSED = [401, 403, 404];

function isRefused(reason: unknown): boolean {
  const status = (reason as { status?: unknown } | null)?.status;
  return typeof status === "number" && REFUSED.includes(status);
}

// A read-only part of a run the card shows next to the run itself (its events, its screenshots). Reloaded whenever
// `refreshKey` changes (the run's updated_at). A caller of this hook must show `failed`.
export function useRunResourceState<T>(path: string | null, refreshKey: unknown): RunResourceState<T> {
  const [loaded, setLoaded] = useState<RunResourceState<T> & { path: string | null }>({ path: null, value: null, failed: false });
  useEffect(() => {
    if (!path) return;
    let current = true;
    readJson<T>(path)
      .then((value) => {
        if (current) setLoaded({ path, value, failed: false });
      })
      .catch((reason: unknown) => {
        if (!current) return;
        setLoaded((last) => ({ path, value: last.path === path && !isRefused(reason) ? last.value : null, failed: true }));
      });
    return () => {
      current = false;
    };
  }, [path, refreshKey]);
  return loaded.path === path ? { value: loaded.value, failed: loaded.failed } : { value: null, failed: false };
}

// For parts without a place for the failure: a failed read shows nothing, never an old value as if it were current.
export function useRunResource<T>(path: string | null, refreshKey: unknown): T | null {
  const { value, failed } = useRunResourceState<T>(path, refreshKey);
  return failed ? null : value;
}
