// Parts of the chat composer: the agent chip, the input enhancements and the footer controls.
import { ComposerInputEnhancements } from "./ComposerInputEnhancements";
import { ComposerFooterControls } from "./ComposerFooterControls";
import type { buildGroupedAgentOptions } from "./composerShellHelpers";
import type { ComposerShellProps } from "./composerShellTypes";
import type { ComposerAgentIdentity } from "./chatAgentGuidance";
import type { ChatLayoutMode } from "./responsive/chatLayoutBreakpoints";
import { useLocale } from "../i18n/index";
import { composerCopy, type ComposerCopy } from "./composer/composerCopy";

function agentRoleTitle(role: ComposerAgentIdentity["role"], copy: ComposerCopy) {
  if (role === "selected") return copy.agentSelected;
  return role === "bound" ? copy.agentBound : copy.agentLatest;
}

export function ComposerAgentChip({ shownAgent, onClear }: { shownAgent: ComposerAgentIdentity; onClear: () => void }) {
  const copy = composerCopy(useLocale());
  return (
    <div className="composer-selected-agents" aria-live="polite">
      <span
        className="composer-agent-chip"
        title={agentRoleTitle(shownAgent.role, copy)}
      >
        <span className="composer-agent-chip__mark">@</span>
        {shownAgent.role === "latest_turn" ? (
          <span className="composer-agent-chip__qualifier">
            {copy.latestTurn}
          </span>
        ) : null}
        <span className="composer-agent-chip__label">
          {/* An unavailable agent has no name to show, only the platform's words. */}
          {shownAgent.availability === "unavailable" ? copy.agentUnavailable : shownAgent.label}
        </span>
        {shownAgent.availability === "inactive" ? (
          <span className="composer-agent-chip__qualifier">
            {copy.inactive}
          </span>
        ) : null}
        {shownAgent.clearable ? (
          <button
            type="button"
            className="composer-agent-chip__remove"
            onClick={onClear}
            aria-label={copy.clearAgent}
          >
            x
          </button>
        ) : null}
      </span>
      {shownAgent.latestTurnNote ? (
        <span className="composer-agent-chip__note">
          {shownAgent.latestTurnNote.replace(/^Latest turn(?=:)/, copy.latestTurn)}
        </span>
      ) : null}
    </div>
  );
}

export function ComposerEnhancements({ props, groupedAgentOptions }: {
  props: ComposerShellProps;
  groupedAgentOptions: ReturnType<typeof buildGroupedAgentOptions>;
}) {
  return (
    <ComposerInputEnhancements
      fileInputRef={props.fileInputRef}
      uploadDraftFiles={props.uploadDraftFiles}
      slashCommand={props.slashCommand}
      slashCommands={props.slashCommands}
      setComposerValue={props.setComposerValue}
      setSlashCommand={props.setSlashCommand}
      handleSend={props.handleSend}
      atMention={props.atMention}
      groupedAgentOptions={groupedAgentOptions}
      handleSelectAtAgent={props.handleSelectAtAgent}
      draftAttachments={props.draftAttachments}
      uploadingAttachments={props.uploadingAttachments}
      removeDraftAttachment={props.removeDraftAttachment}
    />
  );
}

export function ComposerFooter({ props, layoutMode }: { props: ComposerShellProps; layoutMode: ChatLayoutMode }) {
  return (
    <ComposerFooterControls
      layoutMode={layoutMode}
      composerDisabled={props.composerDisabled}
      uploadingAttachments={props.uploadingAttachments}
      fileInputRef={props.fileInputRef}
      runtimePillLabel={props.runtimePillLabel}
      selectedRuntimeTargetId={props.selectedRuntimeTargetId}
      setSelectedRuntimeTargetId={props.setSelectedRuntimeTargetId}
      runtimeOptions={props.runtimeOptions}
      projectPillLabel={props.projectPillLabel}
      selectedProjectId={props.selectedProjectId}
      selectedThinkingLevel={props.selectedThinkingLevel}
      setSelectedThinkingLevel={props.setSelectedThinkingLevel}
      workflowOptions={props.workflowOptions}
      selectedWorkflowKey={props.selectedWorkflowKey}
      setSelectedWorkflowKey={props.setSelectedWorkflowKey}
      workflowPillLabel={props.workflowPillLabel}
      selectedWorkflowCapability={props.selectedWorkflowCapability}
      sttAvailable={props.sttAvailable}
      sttListening={props.sttListening}
      startSTT={props.startSTT}
      selectedSession={props.selectedSession}
      showCanvas={props.showCanvas}
      openCanvas={props.openCanvas}
      ttsEnabled={props.ttsEnabled}
      selectedSessionIsRunning={props.selectedSessionIsRunning}
      selectedSessionIsArchived={props.selectedSessionIsArchived}
      sending={props.sending}
      composerValue={props.composerValue}
      draftAttachments={props.draftAttachments}
      textareaRef={props.textareaRef}
      handleComposerChange={props.handleComposerChange}
      handleStop={props.handleStop}
      handleSend={props.handleSend}
    />
  );
}
