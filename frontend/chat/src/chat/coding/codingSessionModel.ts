// Builds the coding session summary for a work item.
import type {
  CodingAgentChatSession,
  CodingReviewSummary,
  CodingSessionSummary,
} from "./codingTypes";
import type { WorkChangePlan } from "../work/workChangePlanTypes";
import type { WorkChangeUnit } from "../work/workPullRequestTypes";
import type { WorkItem } from "../work/workItemTypes";
import type { WorkStateEvent } from "../../features/work/workSyncWorkflowTypes";
import { codingApprovalEvidence, codingValidationEvidence, recordCount } from "./codingEvidenceModel";
import { unavailableReview } from "./codingReviewSummary";
import {
  codingBlockerCount,
  codingRecordedEvidenceCount,
  deriveCodingState,
  hasCodingIntent,
  labelForState,
  nextActionForSession,
  phaseForState,
  sessionOutcome,
  toneForState,
} from "./codingSessionState";
import {
  extractNamedValues,
  latestAgentSessions,
  latestByVersion,
  latestStateEvent,
  listLength,
  recordValue,
  uniqueStrings,
  type UnknownRecord,
} from "./codingSessionValues";

type CodingSessionInput = {
  item: WorkItem;
  changePlans?: WorkChangePlan[];
  changeUnits?: WorkChangeUnit[];
  stateEvents?: WorkStateEvent[];
  agentSessions?: CodingAgentChatSession[];
  // The item's pull requests from Work → Pull requests (work_pull_requests, D12: the one PR source).
  pullRequestUrls?: string[];
  // The backend reviewer verdict, already bound to the latest plan (codingReviewSummary.ts).
  review?: CodingReviewSummary;
};

type PlanSources = {
  sourceFields: UnknownRecord | null;
  latestPlan: WorkChangePlan | null;
  changeUnits: WorkChangeUnit[];
};

function sessionRepositories({ sourceFields, latestPlan, changeUnits }: PlanSources): string[] {
  return uniqueStrings([
    ...extractNamedValues(sourceFields?.affected_repositories),
    ...extractNamedValues(latestPlan?.affected_repositories, ["repository_name", "repository", "name"]),
    ...changeUnits.map((unit) => unit.repository_name),
  ]);
}

function sessionBranches({ sourceFields, latestPlan, changeUnits }: PlanSources): string[] {
  return uniqueStrings([
    ...extractNamedValues(sourceFields?.planned_branches),
    ...extractNamedValues(latestPlan?.proposed_branches, ["branch_name", "branch", "name"]),
    ...changeUnits.map((unit) => unit.branch_name),
  ]);
}

function sessionEvidence({ sourceFields, latestPlan, pullRequests, stateEvents }: Omit<PlanSources, "changeUnits"> & {
  pullRequests: string[];
  stateEvents: WorkStateEvent[];
}) {
  // Planned files are listed entries; an object's keys are not files.
  const plannedFileCount = listLength(sourceFields?.planned_files) + listLength(latestPlan?.planned_files);
  // Planned checks and required approvals stay separate from recorded results and approvals.
  const validation = codingValidationEvidence(sourceFields, latestPlan);
  const approvals = codingApprovalEvidence(sourceFields, latestPlan);
  const recordedEvidenceCount = codingRecordedEvidenceCount({ sourceFields, pullRequests, validation, approvals, stateEvents });
  // Planning still makes an item relevant to Coding; it is just not shown as evidence.
  const signalCount = recordedEvidenceCount + plannedFileCount + validation.planned + approvals.required;
  return { plannedFileCount, validation, approvals, recordedEvidenceCount, signalCount };
}

type SessionProgress =
  Pick<CodingSessionSummary, "state" | "phase" | "review" | "repositories" | "branches" | "pullRequests" | "blockerCount" | "agentSessions">
  & Pick<PlanSources, "latestPlan" | "changeUnits">;

function sessionNextAction({ state, review, changeUnits, agentSessions, ...progress }: SessionProgress): string {
  const { latestPlan, pullRequests } = progress;
  // An ended session has no next step: its card and detail say what happened.
  if (state === "completed" || state === "cancelled") {
    return sessionOutcome({ state, latestPlan, changeUnits, agentSessions, pullRequests });
  }
  if (state === "changes_requested" && review.status === "block") {
    return `Address the work review decision on plan v${review.planVersion}`;
  }
  return nextActionForSession(progress);
}

function sessionUpdatedAt(
  item: WorkItem,
  latestAgentSession: CodingAgentChatSession | null,
  latestState: WorkStateEvent | null,
): CodingSessionSummary["updatedAt"] {
  return latestAgentSession?.started_at ||
    latestState?.created_at ||
    item.updated_at ||
    item.last_source_updated_at ||
    item.synced_at ||
    null;
}

export function buildCodingSessionSummary({
  item,
  changePlans = [],
  changeUnits = [],
  stateEvents = [],
  agentSessions: unsortedAgentSessions = [],
  pullRequestUrls = [],
  review = unavailableReview("not_loaded"),
}: CodingSessionInput): CodingSessionSummary {
  const latestPlan = latestByVersion(changePlans);
  const sourceFields = recordValue(item.source_fields);
  const repositories = sessionRepositories({ sourceFields, latestPlan, changeUnits });
  const branches = sessionBranches({ sourceFields, latestPlan, changeUnits });
  // Recorded pull requests only (work_pull_requests); a plan's `expected_prs` is intent, never an open PR.
  const pullRequests = uniqueStrings(pullRequestUrls);
  const { signalCount, ...evidence } = sessionEvidence({ sourceFields, latestPlan, pullRequests, stateEvents });
  const latestState = latestStateEvent(stateEvents);
  const agentSessions = latestAgentSessions(unsortedAgentSessions);
  const latestAgentSession = agentSessions[0] || null;
  const state = deriveCodingState({ item, latestPlan, pullRequests, sourceFields, latestState, review });
  const phase = phaseForState(state, latestPlan);
  // A current negative work review is one blocker; a missing or incomplete review is not.
  const blockerCount = codingBlockerCount({ item, latestPlan, sourceFields, stateEvents }) + (review.status === "block" ? 1 : 0);

  return {
    id: item.id,
    sourceKey: item.source_key,
    title: item.title,
    state,
    tone: toneForState(state),
    statusLabel: labelForState(state),
    workItem: item,
    phase,
    nextAction: sessionNextAction({
      state, phase, review, latestPlan, changeUnits, agentSessions, repositories, branches, pullRequests, blockerCount,
    }),
    blockerCount,
    ...evidence,
    isCodingRelevant: hasCodingIntent({
      item, sourceFields, latestPlan, repositories, branches, pullRequests, signalCount, agentSessions,
    }),
    repositories,
    branches,
    pullRequests,
    auditCount: recordCount(sourceFields?.audit_timeline) + stateEvents.length,
    agentSessions,
    latestAgentSession,
    latestPlanStatus: latestPlan?.status || null,
    review,
    updatedAt: sessionUpdatedAt(item, latestAgentSession, latestState),
  };
}
