// The chat composer of the primary workspace, wired to the workspace state and handlers.
import { ApprovalQueueBar } from "./ApprovalQueueBar";
import { pendingDecisions } from "./approvalQueueModel";
import { ComposerShell } from "./ComposerShell";
import type { ComposerShellProps } from "./composerShellTypes";

type ComposerKey = keyof ComposerShellProps;

// The workspace state that reaches the composer under the same name, by what it is about.
const DRAFT_KEYS = [
  "composerValue", "setComposerValue", "handleComposerChange", "handleComposerKeyDown", "textareaRef",
  "draftAttachments", "uploadingAttachments", "removeDraftAttachment", "uploadDraftFiles", "fileInputRef",
  "composerDragActive", "setComposerDragActive", "slashCommand", "setSlashCommand", "editingMessage",
] as const satisfies readonly ComposerKey[];

const TURN_KEYS = [
  "selectedSession", "selectedSessionIsRunning", "composerDisabled", "sending", "handleSend", "handleStop",
  "generateTaskResult", "setGenerateTaskResult", "sttAvailable", "sttListening", "startSTT", "ttsEnabled", "showCanvas",
] as const satisfies readonly ComposerKey[];

const AGENT_KEYS = [
  "atMention", "handleSelectAtAgent", "routingOverridesEnabled", "agentGroups", "selectedAgentGroupId",
  "agentGroupPillLabel", "selectedAgentId", "setSelectedAgentId", "agentPillLabel",
] as const satisfies readonly ComposerKey[];

const RUN_OPTION_KEYS = [
  "selectedRuntimeTargetId", "setSelectedRuntimeTargetId", "runtimePillLabel", "selectedProjectId", "projectPillLabel",
  "selectedThinkingLevel", "setSelectedThinkingLevel", "workflowOptions", "selectedWorkflowKey", "setSelectedWorkflowKey",
  "workflowPillLabel", "selectedWorkflowCapability",
] as const satisfies readonly ComposerKey[];

function pick<K extends ComposerKey>(source: Pick<ComposerShellProps, K>, keys: readonly K[]) {
  return Object.fromEntries(keys.map((key) => [key, source[key]])) as Pick<ComposerShellProps, K>;
}

export function renderWorkspaceComposer(
  props: any,
  shownAgent: any,
  agentNotice: { text: string; href: string } | null,
) {
  const {
    selectedSession, chatState, handleCancelEditMessage, SLASH_COMMANDS, setRoutingOverridesEnabled, setSelectedAgentId,
    setSelectedAgentGroupId, handleAgentGroupChange, filteredAgentOptions, openCanvas, displayTimeline,
  } = props;
  const decisions = pendingDecisions({
    timeline: displayTimeline,
    approvals: chatState?.selectedApprovals,
    proposal: selectedSession?.workflowProposal,
  });
  return (
    <>
    <ApprovalQueueBar key={selectedSession?.id ?? "new"} decisions={decisions} />
    <ComposerShell
      {...pick(props, DRAFT_KEYS)}
      {...pick(props, TURN_KEYS)}
      {...pick(props, AGENT_KEYS)}
      {...pick(props, RUN_OPTION_KEYS)}
      selectedSessionIsArchived={chatState?.selectedSessionIsArchived}
      onCancelEditMessage={handleCancelEditMessage}
      slashCommands={SLASH_COMMANDS}
      setRoutingOverridesEnabled={(enabled) => {
        setRoutingOverridesEnabled(enabled);
        if (!enabled) {
          setSelectedAgentId("");
          setSelectedAgentGroupId("");
        }
      }}
      setSelectedAgentGroupId={handleAgentGroupChange}
      selectedAgentSelectionSource={
        chatState?.selectedSession?.agentSelectionSource ??
        chatState?.selectedAgentSelectionSource ??
        ""
      }
      agentIdentity={shownAgent}
      agentNotice={agentNotice}
      chatAgentOptions={filteredAgentOptions}
      runtimeOptions={chatState?.runtimeOptions ?? []}
      openCanvas={() => openCanvas()}
    />
    </>
  );
}
