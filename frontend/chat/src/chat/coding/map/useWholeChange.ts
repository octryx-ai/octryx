import { useCallback, useEffect, useMemo, useState } from "react";

import type { WholeChange } from "../changes/reviewScope";
import type { ChangeImpact, CodeLocation, GraphRepository } from "./api";
import type { MapImpact } from "./systemMapImpact";
import { loadChangeImpact } from "./transport";
import { indexedFiles, requestedFiles, reviewCoverage } from "./wholeChangeImpact";

type Request = { workspaceId: string; selected: string[]; files: CodeLocation[]; change: string; index: (string | null)[][] };

/** The combined impact of a review. The key names scope, index and diff, so an answer for an earlier one is never shown. */
export function useWholeChange({ workspaceId, selected, repositories, whole, enabled }: {
  workspaceId: string; selected: string[]; repositories: GraphRepository[]; whole?: WholeChange; enabled: boolean;
}) {
  const indexed = useMemo(() => (whole ? indexedFiles(whole, selected, repositories) : []), [whole, selected, repositories]);
  const files = useMemo(() => (whole ? requestedFiles(whole, selected, indexed) : []), [whole, selected, indexed]);
  const key = useMemo(() => {
    if (!enabled || !whole || !files.length) return null;
    const index = repositories.filter((repo) => selected.includes(repo.id)).map((repo) => [repo.id, repo.run_id, repo.revision]);
    const request: Request = { workspaceId, selected, files, change: whole.revision, index };
    return JSON.stringify(request);
  }, [enabled, whole, files, repositories, selected, workspaceId]);
  const [attempt, setAttempt] = useState(0);
  const [settled, setSettled] = useState<{ key: string; result?: ChangeImpact } | null>(null);

  useEffect(() => {
    if (key === null) return undefined;
    const controller = new AbortController();
    const request = JSON.parse(key) as Request;
    const settle = (result?: ChangeImpact) => { if (!controller.signal.aborted) setSettled({ key, result }); };
    setSettled(null);
    loadChangeImpact(request.workspaceId, request.selected, request.files, controller.signal).then(settle, () => settle());
    return () => controller.abort();
  }, [key, attempt]);

  const impact = useMemo<MapImpact | null>(() => {
    if (!whole) return null;
    const current = key !== null && settled?.key === key ? settled : null;
    return {
      whole: { ...reviewCoverage(whole, selected, indexed, current?.result), result: current?.result },
      pending: key !== null && !current,
      unavailable: Boolean(current && !current.result),
    };
  }, [whole, selected, indexed, key, settled]);
  const retry = useCallback(() => setAttempt((count) => count + 1), []);
  return { impact, retry };
}
