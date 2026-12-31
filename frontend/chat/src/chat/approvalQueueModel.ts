import type { ApprovalSummary, WorkflowProposalView } from "../chatDecisionTypes";
import { approvalTexts } from "../features/approval/approvalDetailModel";
import { parseChatTimestamp } from "../features/format/chatTimestamp";
import { readPreviewRecord } from "./approvalBubbleModel";
import { isWorkflowProposalApproval } from "./composer/automaticWorkflow";

type TimelineMessage = { role?: string; createdAt?: string | null; turnTraceId?: string | null };
export type DecisionTimelineItem = {
  id: string;
  kind: string;
  message?: TimelineMessage;
  approval?: ApprovalSummary;
};

/** One waiting decision; `targetId` is the timeline row that answers it, null while that row is not loaded. */
export type PendingDecision = { id: string; targetId: string | null; title: string; at: number };

const timeOf = (value: string | null | undefined) => parseChatTimestamp(value)?.getTime() ?? 0;

// The proposal card sits on the traced answer of the turn that was held: the last one before the next user message.
// Without a loaded user message from the held time or earlier, a loaded answer may belong to a later turn.
function proposalTarget(timeline: readonly DecisionTimelineItem[], heldAt: number): string | null {
  let target: string | null = null;
  let requestLoaded = false;
  for (const { id, message } of timeline) {
    if (!message) continue;
    if (message.role === "user") {
      const at = timeOf(message.createdAt);
      if (at > heldAt) break;
      requestLoaded = at > 0;
      target = null;
    } else if (requestLoaded && message.turnTraceId) {
      target = id;
    }
  }
  return target;
}

function proposalDecision(
  timeline: readonly DecisionTimelineItem[],
  approvals: readonly ApprovalSummary[],
  proposal: WorkflowProposalView | null | undefined,
): PendingDecision[] {
  const held = approvals.find((approval) => approval.status === "pending" && isWorkflowProposalApproval(approval));
  const name = proposal?.workflowTitle || proposal?.workflowKey;
  if (!held || !name || proposal?.status !== "needs_confirmation" || proposal.decision) return [];
  const at = timeOf(held.createdAt);
  return [{ id: held.id, targetId: proposalTarget(timeline, at), title: `Run the workflow "${name}"?`, at }];
}

export function pendingDecisions({ timeline, approvals, proposal }: {
  timeline: readonly DecisionTimelineItem[] | null | undefined;
  approvals: readonly ApprovalSummary[] | null | undefined;
  proposal: WorkflowProposalView | null | undefined;
}): PendingDecision[] {
  const items = timeline ?? [];
  const cards = items.flatMap(({ id, approval }) => (approval?.status === "pending"
    ? [{
        id: approval.id, targetId: id, at: timeOf(approval.createdAt),
        title: approvalTexts(approval, readPreviewRecord(approval.changePreview)).title,
      }]
    : []));
  return [...proposalDecision(items, approvals ?? [], proposal), ...cards].sort((left, right) => left.at - right.at);
}
