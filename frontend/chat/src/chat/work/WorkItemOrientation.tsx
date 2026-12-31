import { text, useLocale } from "../../i18n/index";
import type { WorkWorkflowDefinition } from "../../features/work/workSyncWorkflowTypes";
import { StatusLabel } from "../../layout/StatusLabel";
import { useCanManageWork } from "./workAccess";
import { ExceptionBadges } from "./WorkAreaViews";
import { workStateKey } from "./workBoardColumns";
import { assigneeText, itemExceptions, stateText } from "./WorkItemDetailText";
import { nextStepText, provenanceText } from "./WorkItemNextStep";
import { scrollToPlanSection } from "./workItemStartSection";
import { ourStateTone } from "./workItemState";
import type { WorkItem } from "./workItemTypes";

/** The top of Overview: where the item stands, what comes next and where it comes from. */
export function WorkItemOrientation({ item, workflows, planShown }: {
  item: WorkItem; workflows: WorkWorkflowDefinition[]; planShown: boolean;
}) {
  const locale = useLocale();
  const canManage = useCanManageWork();
  const next = nextStepText(locale, item, canManage);
  return (
    <div className="work-detail__orientation">
      <div className="work-detail__status-strip" data-testid="work-detail-status">
        <StatusLabel label={stateText(locale, item.work_state, workflows)} tone={ourStateTone(item)} testId="work-detail-state" />
        {item.priority ? <span>{text(locale, "Priority", "Priorität")} {item.priority}</span> : null}
        <span data-testid="work-detail-assignee">{assigneeText(locale, item)}</span>
        <ExceptionBadges exceptions={itemExceptions(locale, item)} />
        <a className="work-detail__source-link" href={`/chat?area=coding&work_item_id=${encodeURIComponent(item.id)}`}>
          {text(locale, "Open in Coding Sessions", "In Coding Sessions öffnen")}
        </a>
        {!planShown && workStateKey(item.work_state) === "plan_review" ? (
          <button type="button" className="work-area__button" onClick={scrollToPlanSection}>
            {text(locale, "Review the plan", "Plan prüfen")}
          </button>
        ) : null}
      </div>
      <dl className="work-detail__facts">
        {next ? (
          <div className="work-detail__next" data-testid="work-detail-next">
            <dt>{text(locale, "Next step", "Nächster Schritt")}</dt>
            <dd>{next}</dd>
          </div>
        ) : null}
        <div data-testid="work-detail-provenance">
          <dt>{text(locale, "Origin", "Herkunft")}</dt>
          <dd>{provenanceText(locale, item)}</dd>
        </div>
      </dl>
    </div>
  );
}
