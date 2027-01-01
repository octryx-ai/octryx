import type { WorkChangePlan } from "../work/workChangePlanTypes";
import { planStatusText } from "../work/workPlansText";
import { text, useLocale } from "../../i18n/index";
import { detailText } from "./codingDetailGerman";
import { exactPlanHref } from "./codingWorkActionModel";

// The plan the changes are reviewed against, next to the diff. It opens in a new tab: unsaved feedback stays here.
export function CodingReviewPlanContext({ workItemId, plan, scope }: {
  workItemId: string;
  plan: WorkChangePlan | null;
  scope: string;
}) {
  const locale = useLocale();
  return (
    <section className="coding-review__context" aria-label="Plan">
      <div className="coding-review__section-heading"><span>Plan</span></div>
      {plan ? (
        <>
          <p>{`Plan v${plan.version} · ${planStatusText(locale, plan.status)}`}</p>
          {plan.title ? <p>{plan.title}</p> : null}
          {scope ? <p>{`${text(locale, "Planned change for this file", "Geplante Änderung für diese Datei")}: ${scope}`}</p> : null}
          <a href={exactPlanHref(workItemId, plan.id)} target="_blank" rel="noreferrer">{detailText(locale, "Open the plan in a new tab")}</a>
        </>
      ) : <p>{detailText(locale, "No Change Plan is attached.")}</p>}
    </section>
  );
}
