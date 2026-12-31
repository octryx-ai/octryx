import { useLayoutEffect, useRef, useState } from "react";

import { useWorkItemSelection } from "./useWorkItemSelection";
import { readWorkDetailParam, writeWorkDetailLink } from "./workDetailLink";
import type { WorkChangePlanSummary } from "./workPlanListTypes";
import type { WorkItem } from "./workItemTypes";

// The Work detail selection: which Work Item is open and which of its Change Plans is
// selected by exact id, kept in the address (`work_item_id`, `change_plan_id`) until the Workspace is switched.
export function useWorkDetailSelection(workspaceId: string | null, items: WorkItem[], reloadToken: number, itemRevision = 0) {
  const [selectedItemId, setSelectedItemId] = useState<string | null>(() => readWorkDetailParam("work_item_id"));
  const [selectedPlanId, setSelectedPlanId] = useState<string | null>(() => readWorkDetailParam("change_plan_id"));
  // Bumped after a successful plan decision or new version, so plan lists and counts reload
  // without refetching the open Work Item.
  const [planRevision, setPlanRevision] = useState(0);
  const selection = useWorkItemSelection(selectedItemId, items, reloadToken, undefined, itemRevision);

  function show(workItemId: string | null, changePlanId: string | null) {
    setSelectedItemId(workItemId);
    setSelectedPlanId(workItemId ? changePlanId : null);
    writeWorkDetailLink(workItemId, changePlanId);
  }

  // Null while a link waits for the first known Workspace: that one does not close it.
  const openedIn = useRef<string | null>(workspaceId);
  useLayoutEffect(() => {
    const previous = openedIn.current;
    openedIn.current = workspaceId;
    if (previous === null || previous === workspaceId) return;
    if (selectedItemId || selectedPlanId) show(null, null);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [workspaceId]);

  function open(workItemId: string, changePlanId: string | null) {
    openedIn.current = workspaceId;
    show(workItemId, changePlanId);
  }

  return {
    selectedItemId,
    selectedPlanId,
    selection,
    planRevision,
    markPlansChanged: () => setPlanRevision((revision) => revision + 1),
    openItem: (item: WorkItem) => open(item.id, null),
    // A plan row is only a summary: the detail loads the full Work Item by id and selects this plan.
    openPlan: (plan: WorkChangePlanSummary) => open(plan.work_item_id, plan.id),
    selectPlanVersion: (planId: string) => {
      // A plan generated in the previous Workspace can arrive after the switch.
      if (selectedItemId && openedIn.current === workspaceId) show(selectedItemId, planId);
    },
    close: () => show(null, null),
  };
}
