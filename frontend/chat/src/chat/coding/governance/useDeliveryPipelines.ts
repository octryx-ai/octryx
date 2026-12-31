import { useCallback, useEffect, useState } from "react";

import { loadCodingPipelines, saveCodingPipeline } from "../../work/workCodingApi";
import type { WorkCodingPipelineConfig } from "../../work/workCodingPipelineTypes";
import { checkFromDraft, checksOf, type NewCheck } from "./deliveryPipelineChecks";

export type AddingCheck = { configId: string; draft: NewCheck };

const messageOf = (failure: unknown, fallback: string) => (failure instanceof Error ? failure.message : fallback);

// The active delivery pipelines of a Workspace (its own and the ones for every Workspace), and changes to their checks.
export function useDeliveryPipelines(workspaceId: string) {
  const [configs, setConfigs] = useState<WorkCodingPipelineConfig[] | null>(null);
  const [adding, setAdding] = useState<AddingCheck | null>(null);
  const [error, setError] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    try {
      const all = await loadCodingPipelines();
      setConfigs(all.filter((config) => config.is_active && (!config.project_id || config.project_id === workspaceId)));
    } catch (failure) {
      setError(messageOf(failure, "Could not load the delivery pipeline."));
    }
  }, [workspaceId]);
  useEffect(() => { void refresh(); }, [refresh]);

  async function addCheck(config: WorkCodingPipelineConfig, draft: NewCheck) {
    const { check, problem } = checkFromDraft(draft);
    if (problem !== undefined) {
      setError(problem);
      return;
    }
    try {
      await saveCodingPipeline({ ...config, checks: [...checksOf(config), check] } as Partial<WorkCodingPipelineConfig>);
      setAdding(null);
      setError(null);
      await refresh();
    } catch (failure) {
      setError(messageOf(failure, "Could not add the check."));
    }
  }

  async function removeCheck(config: WorkCodingPipelineConfig, key: string) {
    try {
      await saveCodingPipeline({ ...config, checks: checksOf(config).filter((check) => check.key !== key) } as Partial<WorkCodingPipelineConfig>);
      await refresh();
    } catch (failure) {
      setError(messageOf(failure, "Could not remove the check."));
    }
  }

  return { configs, adding, setAdding, error, refresh, addCheck, removeCheck };
}
