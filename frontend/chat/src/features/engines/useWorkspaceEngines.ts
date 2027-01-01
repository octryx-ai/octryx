import { useEffect, useState } from "react";

import { loadWorkspaceEngines } from "./engineApi";
import { readWorkspaceEngines, type WorkspaceEngines } from "./engineModel";
import type { EngineLoadProblem } from "./engineText";

/** A Workspace's engine setting with what applies to the caller there; loaded again when the Workspace changes. */
export function useWorkspaceEngines(projectId: string) {
  const [answer, setAnswer] = useState<WorkspaceEngines | null>(null);
  const [problem, setProblem] = useState<EngineLoadProblem | null>(null);
  useEffect(() => {
    let current = true;
    setAnswer(null);
    setProblem(null);
    if (!projectId) return () => { current = false; };
    loadWorkspaceEngines(projectId).then((payload) => {
      if (!current) return;
      const read = readWorkspaceEngines(payload);
      if (read) setAnswer(read); else setProblem("unreadable");
    }).catch(() => { if (current) setProblem("unavailable"); });
    return () => { current = false; };
  }, [projectId]);
  return { answer, setAnswer, problem };
}
