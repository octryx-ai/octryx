import { useCallback, useEffect, useState } from "react";
import { workspaceKnowledgeApi } from "../../features/workspaceKnowledge/workspaceKnowledgeApi";
import type { UploadResult } from "../../features/workspaceKnowledge/workspaceKnowledgeTypes";
import { isSettled, stageOfRevision, startProgress } from "./uploadProgress";
import type { UploadProgress } from "./uploadProgress";

const CHECK_EVERY_MS = 5000;
const MAX_CHECKS = 60;

// Follows the last uploaded revision through the source detail until it is indexed; after MAX_CHECKS it pauses.
export function useUploadProgress(workspaceId: string) {
  const [progress, setProgress] = useState<UploadProgress | null>(null);
  const [round, setRound] = useState(0);
  const sourceId = progress?.sourceId;
  const revisionId = progress?.revisionId;

  useEffect(() => {
    if (!sourceId || !revisionId) return undefined;
    let live = true;
    let timer: ReturnType<typeof setTimeout> | undefined;
    let checks = 0;
    const update = (patch: Partial<UploadProgress>) => setProgress((current) => (current ? { ...current, ...patch } : current));
    const check = async () => {
      checks += 1;
      let settled = false;
      try {
        const detail = await workspaceKnowledgeApi.sourceDetail(workspaceId, sourceId);
        if (!live) return;
        const revision = detail.revisions.find((item) => item.revision_id === revisionId);
        if (revision) {
          const stage = stageOfRevision(revision);
          settled = isSettled(stage);
          update({ stage, problem: null });
        } else {
          update({ problem: { kind: "missing" } });
        }
      } catch (failure) {
        if (!live) return;
        update({ problem: { kind: "request", detail: failure instanceof Error ? failure.message : String(failure) } });
      }
      if (settled) return;
      if (checks >= MAX_CHECKS) update({ paused: true });
      else timer = setTimeout(() => void check(), CHECK_EVERY_MS);
    };
    void check();
    return () => {
      live = false;
      clearTimeout(timer);
    };
  }, [workspaceId, sourceId, revisionId, round]);

  const track = useCallback((result: UploadResult, title: string) => {
    setProgress(startProgress(result, title));
    setRound((value) => value + 1);
  }, []);
  const checkAgain = useCallback(() => {
    setProgress((current) => (current ? { ...current, paused: false, problem: null } : current));
    setRound((value) => value + 1);
  }, []);
  const dismiss = useCallback(() => setProgress(null), []);

  return { progress, track, checkAgain, dismiss };
}
