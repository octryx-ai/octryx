import { useEffect, useState } from "react";
import { webSearchApi } from "../../features/workspaceKnowledge/workspaceKnowledgeApi";
import type { WebSearchOverview } from "../../features/workspaceKnowledge/workspaceKnowledgeTypes";

// The workspace's web-search source registry: its overview, changes to it, and the provider check.
export function useResearchSources(workspaceId: string) {
  const [overview, setOverview] = useState<WebSearchOverview | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [checkProblem, setCheckProblem] = useState<string | null>(null);
  useEffect(() => {
    let active = true;
    void webSearchApi.overview(workspaceId).then(
      (result) => { if (active) setOverview(result); },
      (failure: unknown) => { if (active) setError(failure instanceof Error ? failure.message : String(failure)); },
    );
    return () => { active = false; };
  }, [workspaceId]);
  const run = async (action: () => Promise<WebSearchOverview>, done?: () => void) => {
    setBusy(true); setError(null); setNotice(null);
    try { setOverview(await action()); done?.(); }
    catch (failure) { setError(failure instanceof Error ? failure.message : String(failure)); }
    finally { setBusy(false); }
  };
  const canary = async () => {
    setBusy(true); setError(null); setNotice(null);
    try {
      const result = await webSearchApi.canary(workspaceId);
      setCheckProblem(result.healthy ? null : result.reason.replaceAll("_", " "));
      if (result.healthy) setNotice(result.provider);
    } catch (failure) { setCheckProblem(failure instanceof Error ? failure.message : String(failure)); }
    // Reloading the list is a separate step: its failure is not a failed provider check.
    try { setOverview(await webSearchApi.overview(workspaceId)); }
    catch (failure) { setError(failure instanceof Error ? failure.message : String(failure)); }
    finally { setBusy(false); }
  };
  return { overview, busy, error, notice, checkProblem, run, canary };
}
