// One timeline row of the primary workspace: a message bubble or an approval bubble.
import type { ComponentProps } from "react";

import { MessageBubble } from "./MessageBubble";
import { ApprovalBubble } from "./ApprovalBubble";

type MessageProps = ComponentProps<typeof MessageBubble>;
type ApprovalProps = ComponentProps<typeof ApprovalBubble>;

type MessageItem = { id: string; message: MessageProps["message"] };
type ApprovalItem = { id: string; approval: ApprovalProps["approval"] };

type MessageRowContext = Pick<MessageProps, "currentUserName" | "currentUserEmail" | "workflowOptions"> & {
  selectedSession: { id?: string; workflowProposal?: MessageProps["workflowProposal"] } | null;
  chatState: { selectedSessionIsArchived?: boolean } | null;
  selectedSessionIsRunning: boolean;
  sending: boolean;
  composerDisabled: boolean;
  chatTheme: MessageProps["theme"];
  referencedArtifactsByMessageId: Map<string, NonNullable<MessageProps["referencedArtifacts"]>>;
  assistantRetryPromptByMessageId: Map<string, string>;
  handleSubmitMessageFeedback: MessageProps["onSubmitFeedback"];
  handleReuseMessage: MessageProps["onReuseMessage"];
  handleEditMessage: MessageProps["onEditMessage"];
  handleRetryFromMessage: MessageProps["onRetryFromMessage"];
  handleRetryFromToolEvent: MessageProps["onRetryFromToolEvent"];
  handleRetryPrompt: MessageProps["onRetryPrompt"];
  handleWorkflowDecision: MessageProps["onWorkflowDecision"];
  setPreviewArtifact: MessageProps["onPreviewArtifact"];
  loadTurnTrace: MessageProps["onLoadTurnTrace"];
};

type ApprovalRowContext = {
  selectedSession: { canGrantStandingConfirmation?: boolean } | null;
  chatState: { currentUser?: { id?: string } | null } | null;
  composerDisabled: boolean;
  approvalRetryPromptById: Map<string, string>;
  handleApprovalDecision: ApprovalProps["onDecision"];
  handleRetryFromApproval: ApprovalProps["onRetryFromApproval"];
  handleRetryFromChangePreview: ApprovalProps["onRetryFromChangePreview"];
};

function renderMessageRow(
  { id, message }: MessageItem,
  context: MessageRowContext,
  repeatsTurnContext: boolean,
  intermediateToolStep: boolean,
) {
  const { selectedSession } = context;
  return (
    <MessageBubble
      key={id}
      message={message}
      sessionId={selectedSession?.id}
      currentUserName={context.currentUserName}
      currentUserEmail={context.currentUserEmail}
      referencedArtifacts={
        context.referencedArtifactsByMessageId.get(message.id) ?? []
      }
      feedbackDisabled={
        context.sending ||
        context.selectedSessionIsRunning ||
        !selectedSession ||
        Boolean(context.chatState?.selectedSessionIsArchived)
      }
      onSubmitFeedback={context.handleSubmitMessageFeedback}
      onReuseMessage={context.handleReuseMessage}
      onEditMessage={context.handleEditMessage}
      onRetryFromMessage={context.handleRetryFromMessage}
      onRetryFromToolEvent={context.handleRetryFromToolEvent}
      onRetryPrompt={context.handleRetryPrompt}
      onWorkflowDecision={context.handleWorkflowDecision}
      workflowProposal={selectedSession?.workflowProposal ?? null}
      workflowOptions={context.workflowOptions}
      repeatsTurnContext={repeatsTurnContext}
      intermediateToolStep={intermediateToolStep}
      onPreviewArtifact={context.setPreviewArtifact}
      onLoadTurnTrace={context.loadTurnTrace}
      retryPrompt={context.assistantRetryPromptByMessageId.get(message.id)}
      actionsDisabled={context.composerDisabled}
      theme={context.chatTheme}
    />
  );
}

function renderApprovalRow({ id, approval }: ApprovalItem, context: ApprovalRowContext) {
  return (
    <ApprovalBubble
      key={id}
      approval={approval}
      retryPrompt={
        context.approvalRetryPromptById.get(approval.id) ?? null
      }
      actionsDisabled={context.composerDisabled}
      canGrantStandingConfirmation={
        context.selectedSession?.canGrantStandingConfirmation === true
      }
      currentUserId={context.chatState?.currentUser?.id ?? null}
      onDecision={(record, decision) => context.handleApprovalDecision(record, decision)}
      onRetryFromApproval={context.handleRetryFromApproval}
      onRetryFromChangePreview={context.handleRetryFromChangePreview}
    />
  );
}

export function renderWorkspaceTimelineItem(
  item: any,
  props: any,
  repeatedTurnMessages: Set<string>,
  intermediateToolMessages: Set<string>,
) {
  return item.kind === "message"
    ? renderMessageRow(item, props, repeatedTurnMessages.has(item.message.id), intermediateToolMessages.has(item.message.id))
    : renderApprovalRow(item, props);
}
