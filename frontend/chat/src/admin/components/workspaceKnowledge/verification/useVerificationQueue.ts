import { useCallback, useEffect, useRef, useState } from "react";
import { verificationApi } from "./verificationApi";
import type { VerificationItem } from "./verificationApi";
import { mergeVerifications } from "./verificationModel";

export const failureText = (err: unknown) => (err instanceof Error ? err.message : String(err));

/** Signed out, not allowed or gone: what was read before may no longer be shown. */
export const accessLost = (err: unknown) =>
  [401, 403, 404, 410].includes(Number((err as { status?: unknown } | null)?.status));

// The queue of one Workspace, loaded on mount. Only the newest list request may fill it.
function useQueuePage(workspaceId: string) {
  const [items, setItems] = useState<VerificationItem[] | null>(null);
  const [nextCursor, setNextCursor] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const [lost, setLost] = useState(false);
  const latest = useRef(0);
  const inFlight = useRef(false);
  const mounted = useRef(false);

  const load = useCallback(async (cursor: string | null) => {
    const turn = ++latest.current;
    inFlight.current = true;
    setLoading(true);
    setProblem(null);
    try {
      const page = await verificationApi.list(workspaceId, cursor);
      if (turn !== latest.current) return;
      setItems((known) => mergeVerifications(cursor ? known ?? [] : [], page.items));
      setNextCursor(page.next_cursor);
      setLost(false);
    } catch (err) {
      if (turn !== latest.current) return;
      setProblem(failureText(err));
      setLost(accessLost(err));
      if (accessLost(err)) {
        setItems(null);
        setNextCursor(null);
      }
    } finally {
      if (turn === latest.current) {
        inFlight.current = false;
        setLoading(false);
      }
    }
  }, [workspaceId]);

  useEffect(() => {
    mounted.current = true;
    void load(null);
    return () => {
      mounted.current = false;
      latest.current += 1;
      inFlight.current = false;
    };
  }, [load]);

  return { items, setItems, nextCursor, setNextCursor, loading, problem, lost, load, mounted, inFlight };
}

export function useVerificationQueue(workspaceId: string) {
  const { items, setItems, nextCursor, setNextCursor, loading, problem, lost, load, mounted, inFlight } =
    useQueuePage(workspaceId);

  // A list read before the review was saved would bring the old case back, so it is read again.
  const replace = (next: VerificationItem) => {
    setItems((known) => known && mergeVerifications(known, [next]));
    if (inFlight.current) void load(null);
  };

  // After a refused review nothing read earlier stays; the server decides again what may be listed.
  const restart = () => {
    if (!mounted.current) return;
    setItems(null);
    setNextCursor(null);
    void load(null);
  };

  return { items, nextCursor, loading, problem, lost, load, replace, restart };
}
