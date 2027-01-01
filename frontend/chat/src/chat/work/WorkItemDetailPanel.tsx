import { useState, type ReactNode } from "react";
import { useCanManageWork } from "./workAccess";

import { text, useLocale, type Locale } from "../../i18n/index";
import type { WorkItem } from "./workItemTypes";
import type { WorkWorkflowDefinition } from "../../features/work/workSyncWorkflowTypes";
import { WorkChangePlans } from "./WorkChangePlans";
import { WorkReviewerRecommendations } from "./WorkReviewerRecommendations";
import { WorkItemSource } from "./WorkItemSource";
import { WorkItemAnalysis } from "./incident/WorkItemAnalysis";
import { WorkItemRuns } from "./WorkItemRuns";
import { TaskList } from "../workflowRun/TaskList";
import { taskProgress } from "../workflowRun/taskListModel";
import "../workflowRun/workflowRun.css";
import { workflowsForItem } from "./workTransitionModel";
import { isClosedItem } from "./workItemClose";
import { firstString, hasDetailValue, optionalSourceObject, rawFields } from "./workItemDetailValues";
import {
  AutomationEligibility, DetailDisclosure, DetailSection, FutureData, LifecycleSummary,
} from "./WorkItemDetailParts";
import { WorkItemActivityTab, WorkItemDetailHeaderActions, WorkItemStartSection } from "./WorkItemDetailSections";
import { sourceTabText } from "./WorkItemDetailText";
import { WorkItemOrientation } from "./WorkItemOrientation";
import { WorkItemSourceTab } from "./WorkItemSourceTab";
import type { WorkItemDetailTab } from "./workItemDetailTab";
import { PLAN_SECTION_ID, scrollToStartSection } from "./workItemStartSection";
import { useWorkItemDetailData, type WorkItemDetailData } from "./useWorkItemDetailData";
import { PullRequestList } from "./WorkItemRepositoryParts";
import { RepositoryImpactMap } from "./RepositoryImpactMap";
import { SidePanel } from "../../layout/SidePanel";
import { AdvancedSection } from "../../layout/FormSection";
import type { ProjectOption } from "../../chatOptionTypes";

// The Work Item detail: the design system's side panel over the dimmed board or list, or the same content
// as a page. Tabs Overview | Activity | <source>; the header carries Open in <source>, Close item and Start workflow.
// Overview stays lean: where the item stands and what comes next, the request and the item's runs (if any); the start
// form (and the move to another state) appears only after "Start workflow". The source's fields only on its tab.

type OverviewProps = {
  item: WorkItem;
  workflows: WorkWorkflowDefinition[];
  projects: ProjectOption[];
  focusPlanId: string | null;
  changePlanSection: ReactNode;
  startSection: ReactNode;
  acceptanceCriteria: string;
  data: WorkItemDetailData;
};

function WorkItemOverview({ item, workflows, projects, focusPlanId, changePlanSection, startSection, acceptanceCriteria, data }: OverviewProps) {
  const locale = useLocale();
  const canManage = useCanManageWork();
  const capturedReviewers = optionalSourceObject(item, "reviewers");
  const hasCapturedReviewers = hasDetailValue(capturedReviewers);
  return (
      <>
        {focusPlanId ? changePlanSection : null}
        <WorkItemOrientation item={item} workflows={workflows} planShown={Boolean(focusPlanId)} />
        {startSection}
        <WorkItemRuns key={item.id} item={item} />
        <WorkItemSource item={item} projects={projects} acceptanceCriteria={acceptanceCriteria} part="request" />
        {item.task_list?.length ? (
          <DetailSection title={`${text(locale, "Tasks", "Aufgaben")} · ${taskProgress(item.task_list)}`}>
            <div data-testid="work-detail-tasks"><TaskList items={item.task_list} /></div>
          </DetailSection>
        ) : null}
        {focusPlanId ? null : changePlanSection}
        <DetailSection title={text(locale, "Analysis", "Analyse")}>
          <WorkItemAnalysis key={item.id} item={item} />
        </DetailSection>
        <DeliveryContext item={item} data={data} locale={locale} />
        {/* The server answers recommendations only to the Work role; reviewers recorded on the item are for every reader. */}
        {canManage || hasCapturedReviewers ? (
          <DetailDisclosure title={text(locale, "Reviewer Recommendations", "Empfohlene Reviewer")} testId="work-detail-reviewers">
            {hasCapturedReviewers ? <FutureData value={capturedReviewers} /> : null}
            {canManage ? <WorkReviewerRecommendations key={item.id} item={item} /> : null}
          </DetailDisclosure>
        ) : null}
        <AdvancedSection label={text(locale, "Automation and lifecycle", "Automatisierung und Ablauf")} testId="work-detail-advanced">
          <DetailSection title={text(locale, "Octryx Automation", "Octryx-Automatisierung")}>
            <AutomationEligibility item={item} />
          </DetailSection>
          <DetailSection title={text(locale, "Execution Lifecycle", "Ausführungsverlauf")}>
            {data.lifecycleError ? <p className="work-detail__empty" role="alert">{data.lifecycleError}</p> : null}
            {data.lifecycleError ? null : <LifecycleSummary lifecycle={data.lifecycle} item={item} />}
          </DetailSection>
        </AdvancedSection>
      </>
  );
}

// Repository impact and pull requests only once there is something to show (or a failed load).
function DeliveryContext({ item, data, locale }: { item: WorkItem; data: WorkItemDetailData; locale: Locale }) {
  return (
    <>
      {data.changeUnits.length || data.changeUnitError ? (
        <DetailSection title={text(locale, "Repository Impact", "Betroffene Repositories")}>
          {data.changeUnitError ? <p className="work-detail__empty" role="alert">{data.changeUnitError}</p> : null}
          <RepositoryImpactMap key={item.id} itemKey={item.source_key} changeUnits={data.changeUnits} pullRequests={data.pullRequests} />
        </DetailSection>
      ) : data.changeUnitsLoaded ? (
        <p className="work-detail__empty" data-testid="work-impact-unknown">
          {text(locale, "Repository impact: not determined yet.", "Betroffene Repositories: noch nicht ermittelt.")}
        </p>
      ) : null}
      {data.pullRequests.length ? (
        <DetailSection title={text(locale, "Pull requests", "Pull Requests")}>
          <PullRequestList pullRequests={data.pullRequests} />
        </DetailSection>
      ) : null}
    </>
  );
}

function itemAcceptanceCriteria(item: WorkItem) {
  const fields = rawFields(item);
  return firstString(
    item.source_fields?.acceptance_criteria,
    fields.acceptanceCriteria,
    fields.customfield_acceptance_criteria,
  );
}

type WorkItemDetailPanelProps = {
  item: WorkItem;
  workflows: WorkWorkflowDefinition[];
  // Workspace names, and a reload after an applied transition.
  projects?: ProjectOption[];
  onItemChanged?: () => void;
  onClose: () => void;
  // The Change Plan opened from a plan list or link; it is shown and decided by this exact id.
  focusPlanId?: string | null;
  onSelectPlan?: (planId: string) => void;
  onPlansChanged?: () => void;
  mode?: "panel" | "page";
  pageHref?: string;
};

export function WorkItemDetailPanel({ item, workflows, onClose, focusPlanId = null, onSelectPlan, onPlansChanged,
  projects = [], onItemChanged, mode = "panel", pageHref }: WorkItemDetailPanelProps) {
  const locale = useLocale();
  const [tab, setTab] = useState<WorkItemDetailTab>("overview");
  const [starting, setStarting] = useState(false);
  const canManage = useCanManageWork();
  const data = useWorkItemDetailData(item.id, setTab, setStarting);
  const acceptanceCriteria = itemAcceptanceCriteria(item);

  const changed = () => { data.setTimelineKey((value) => value + 1); onItemChanged?.(); };
  const startWorkflow = () => { setTab("overview"); setStarting(true); scrollToStartSection(); };
  const movable = workflowsForItem(item, workflows).length > 0;
  // A closed item starts no run; it can still be moved (e.g. reopened) when a workflow covers it.
  const closed = isClosedItem(item);
  const actionLabel = closed ? text(locale, "Move item", "Vorgang verschieben") : text(locale, "Start workflow", "Workflow starten");

  // Mounted once: directly under the heading when a plan was chosen (from a plan list or a
  // `change_plan_id` link), otherwise in its usual place after the delivery context. Keyed by item
  // so a switch to another item never shows the previous item's plans.
  const changePlanSection = (
    <DetailSection id={PLAN_SECTION_ID}
      title={focusPlanId ? text(locale, "Selected Change Plan", "Ausgewählter Änderungsplan") : text(locale, "Change Plan", "Änderungsplan")}>
      <WorkChangePlans key={item.id} item={item} workflows={workflows} focusPlanId={focusPlanId}
        onSelectPlan={onSelectPlan} onPlansChanged={onPlansChanged} />
    </DetailSection>
  );
  const startSection = starting && canManage ? (
    <WorkItemStartSection item={item} workflows={workflows} actionLabel={actionLabel} closed={closed} movable={movable}
      onCancel={() => setStarting(false)} onApplied={changed} />
  ) : null;

  return (
    <SidePanel
      title={item.source_key}
      subtitle={item.title}
      onClose={onClose}
      mode={mode}
      pageHref={pageHref}
      headerActions={<WorkItemDetailHeaderActions item={item} onClosed={changed} showStart={!((closed && !movable) || !canManage)}
        closed={closed} starting={starting} actionLabel={actionLabel} onStart={startWorkflow} backButton={mode === "page"} onBack={onClose} />}
      testId="work-item-panel"
      tabs={detailTabs(locale, tab, setTab, item)}
    >
      <div className="work-detail" aria-label={text(locale, "Work Item detail", "Vorgangsdetails")} data-testid="work-item-detail">
        {tab === "overview" ? (
          <WorkItemOverview item={item} workflows={workflows} projects={projects} focusPlanId={focusPlanId}
            changePlanSection={changePlanSection} startSection={startSection} acceptanceCriteria={acceptanceCriteria} data={data} />
        ) : tab === "activity" ? <WorkItemActivityTab item={item} workflows={workflows} timelineKey={data.timelineKey} />
          : <WorkItemSourceTab item={item} projects={projects} acceptanceCriteria={acceptanceCriteria} />}
      </div>
    </SidePanel>
  );
}

function detailTabs(locale: Locale, tab: WorkItemDetailTab, setTab: (tab: WorkItemDetailTab) => void, item: WorkItem) {
  return {
    label: text(locale, "Work item detail", "Vorgangsdetails"),
    idPrefix: "work-item-detail",
    value: tab,
    onChange: (key: string) => setTab(key as WorkItemDetailTab),
    tabs: [
      { key: "overview", label: text(locale, "Overview", "Übersicht") },
      { key: "activity", label: text(locale, "Activity", "Aktivität") },
      { key: "source", label: sourceTabText(locale, item.source_type) },
    ],
  };
}
