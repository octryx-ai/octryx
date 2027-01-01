// The Workflows list's state: the overview, the search and filters, the open workflow, unsaved-edit guarding and
// the On/Off switch per workflow.
import { useCallback, useEffect, useState } from "react";

import { useAdminNavigation } from "../../../../features/navigation/adminNavigation";
import { holdNavigation } from "../../../../features/navigation/leaveGuard";
import type { ReadJsonFn } from "../../../hooks/useAdminTabLoader.types";
import { useRemembered } from "../rememberedState";
import {
  activeFirst, readOpenWorkflow, requestLeave, type ActivityFilter, type ListedWorkflow, type OpenWorkflow,
} from "./workflowListModel";
import type { WorkflowProblem } from "./workflowProblems";
import {
  WORKFLOWS_OVERVIEW_PATH, flowActivePath, readWorkflowsOverview, type ScopeFilter, type WorkflowsOverview,
} from "./workflowsModel";

function useListFilters() {
  const [query, setQuery] = useRemembered("workflows.query", "");
  const [capability, setCapability] = useRemembered("workflows.capability", "");
  const [scope, setScope] = useRemembered<ScopeFilter>("workflows.scope", "all");
  const [activity, setActivity] = useRemembered<ActivityFilter>("workflows.activity", "all");
  const [filtersOpen, setFiltersOpen] = useRemembered("workflows.filtersOpen", false);
  const [showTestFlows, setShowTestFlows] = useRemembered("workflows.showTestFlows", false);
  const [keptIds, setKeptIds] = useState<string[]>([]);
  const chooseActivity = (next: ActivityFilter) => { setKeptIds([]); setActivity(next); };
  const resetFilters = () => { setQuery(""); setCapability(""); setScope("all"); chooseActivity("all"); setShowTestFlows(false); };
  return {
    query, setQuery, capability, setCapability, scope, setScope, activity, chooseActivity, filtersOpen, setFiltersOpen,
    showTestFlows, setShowTestFlows, keptIds, setKeptIds, resetFilters,
  };
}

export function useWorkflowListState(readJson: ReadJsonFn) {
  const { openAdminTab } = useAdminNavigation();
  const [overview, setOverview] = useState<WorkflowsOverview | null>(null);
  const [problem, setProblem] = useState<WorkflowProblem | null>(null);
  const [loading, setLoading] = useState(false);
  const filters = useListFilters();
  const { setKeptIds } = filters;
  const [open, setOpen] = useState<OpenWorkflow>(() => readOpenWorkflow(window.location.search));
  // Unsaved edits in the open editor (it reports them); leaving waits for the ConfirmDialog.
  const [dirty, setDirty] = useState(false);
  const [pendingLeave, setPendingLeave] = useState<(() => void) | null>(null);
  const leave = (action: () => void) => {
    const pending = requestLeave(dirty, () => { setDirty(false); action(); });
    if (pending) setPendingLeave(() => pending);
  };
  // The app's own navigation (header, menus, Back) waits for the same dialog.
  useEffect(() => (dirty ? holdNavigation((next) => setPendingLeave(() => next)) : undefined), [dirty]);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      setOverview(activeFirst(readWorkflowsOverview(await readJson<unknown>(WORKFLOWS_OVERVIEW_PATH))));
      setKeptIds([]);
      setProblem(null);
    } catch (error) {
      setProblem({ action: "load", error });
    } finally {
      setLoading(false);
    }
  }, [readJson, setKeptIds]);
  useEffect(() => { void load(); }, [load]);

  // On/Off per workflow (platform admins; an optional shipped workflow starts off): only new starts change.
  const [switchingIds, setSwitchingIds] = useState<string[]>([]);
  const toggleActive = async (item: ListedWorkflow, active: boolean) => {
    if (switchingIds.includes(item.id)) return;
    setSwitchingIds((current) => [...current, item.id]);
    setProblem(null);
    try {
      await readJson<unknown>(flowActivePath(item.id), {
        method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ active }),
      });
      setKeptIds((current) => [...current, item.id]);
      setOverview((current) => current && {
        ...current, flows: current.flows.map((row) => (row.flowId === item.id ? { ...row, isActive: active } : row)),
      });
    } catch (error) {
      setProblem({ action: active ? "switchOn" : "switchOff", error, flowId: item.id, name: item.title || item.key });
    } finally {
      setSwitchingIds((current) => current.filter((id) => id !== item.id));
    }
  };
  return {
    ...filters, openAdminTab, overview, problem, setProblem, loading, open, setOpen, setDirty, pendingLeave, setPendingLeave,
    leave, load, switchingIds, toggleActive,
  };
}

export type WorkflowListState = ReturnType<typeof useWorkflowListState>;
