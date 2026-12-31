import { useEffect, useState } from "react";

import { text, useLocale } from "../../i18n/index";
import { SegmentedTabs } from "../../layout/SegmentedTabs";
import { loadChangePlanSummaries } from "./workPlanListApi";
import { DEFAULT_PLAN_LIST_FILTER, planListQuery, planTotal } from "./workPlanListModel";
import { PLAN_STATUS } from "./planStatus";
import { WorkListRefresh } from "./WorkListRefresh";
import { WorkPlanList } from "./WorkPlanList";
import type { WorkChangePlanSummary } from "./workPlanListTypes";

export type WorkPlansTab = "all" | "review";

// The plans per status, for the tabs' counts.
function usePlanCounts(projectId: string, reloadKey: string | number) {
  const [counts, setCounts] = useState<Record<string, number> | null>(null);
  const [busy, setBusy] = useState(true);
  const [attempt, setAttempt] = useState(0);
  // One key for the counts and the list, so a refresh here never leaves the tabs behind the rows.
  const listKey = `${reloadKey}:${attempt}`;
  useEffect(() => {
    let active = true;
    setBusy(true);
    loadChangePlanSummaries({ ...planListQuery("plans", DEFAULT_PLAN_LIST_FILTER), projectId, limit: 1 })
      .then((page) => active && setCounts(page.status_counts))
      .catch(() => active && setCounts(null))
      .finally(() => active && setBusy(false));
    return () => { active = false; };
  }, [projectId, listKey]);
  return { counts, busy, listKey, refresh: () => setAttempt((value) => value + 1) };
}

// Work → Delivery → Plans: one page with two tabs over the same plans, All plans and Waiting for
// review (`queue=review`). Who may approve is the Approval rule, not set here.
export function WorkPlansPage({ tab, onTab, projectId, reloadKey, selectedPlanId, onOpenPlan, onOpenApprovalRule, onOpenWorkItems, onRefresh }: {
  tab: WorkPlansTab;
  onTab: (tab: WorkPlansTab) => void;
  projectId: string;
  reloadKey: string | number;
  selectedPlanId: string | null;
  onOpenPlan: (plan: WorkChangePlanSummary) => void;
  onOpenApprovalRule: () => void;
  onOpenWorkItems?: () => void;
  // Reloads the whole Work page, these plans included (through `reloadKey`); without it only the plans.
  onRefresh?: () => void;
}) {
  const locale = useLocale();
  const { counts, busy, listKey, refresh } = usePlanCounts(projectId, reloadKey);
  const total = counts ? planTotal(counts) : null;
  const waiting = counts ? counts[PLAN_STATUS.readyForReview] ?? 0 : null;
  const panel = total
    ? { role: "tabpanel", id: `work-plans-panel-${tab}`, "aria-labelledby": `work-plans-tab-${tab}` }
    : {};
  return (
    <div className="work-intake">
      <div className="work-list-head">
        {total ? (
          <SegmentedTabs label={text(locale, "Plans", "Pläne")} idPrefix="work-plans" panelId={`work-plans-panel-${tab}`} value={tab}
            onChange={(key) => onTab(key as WorkPlansTab)}
            tabs={[
              { key: "all", label: text(locale, "All plans", "Alle Pläne"), count: total },
              { key: "review", label: text(locale, "Waiting for review", "Wartet auf Prüfung"), count: waiting ?? undefined },
            ]} />
        ) : null}
        <WorkListRefresh label={text(locale, "Refresh plans", "Pläne aktualisieren")} busy={busy}
          onRefresh={onRefresh ?? refresh} />
      </div>
      <div {...panel}>
        <WorkPlanList mode={total === 0 ? "plans" : tab === "review" ? "reviews" : "plans"} projectId={projectId} reloadKey={listKey}
          selectedPlanId={selectedPlanId} onOpenPlan={onOpenPlan} onOpenWorkItems={onOpenWorkItems} />
      </div>
      {total ? (
        <p className="admin-panel__hint">
          {text(locale, "A plan says what is intended; what really happened is recorded under Runs.",
            "Ein Plan sagt, was vorgesehen ist; was wirklich geschah, steht unter Läufe.")}{" "}
          {text(locale, "Who may approve is set in the", "Wer freigeben darf, regelt die")}{" "}
          <button type="button" className="work-link" onClick={onOpenApprovalRule}>
            {text(locale, "Approval rule", "Freigaberegel")}
          </button>.
        </p>
      ) : null}
    </div>
  );
}
