// Parts of the composer footer: the message actions, the settings with their one-line summary, the send/stop button and
// the token insert into the message at the cursor.
import { SendIcon } from "./composerIcons";
import { StopIcon } from "./ChatShellIcons";
import { ComposerRoutingPills } from "./composer/ComposerRoutingPills";
import { RunOnControls } from "./devices/RunOnControls";
import { useExecutionTarget } from "../features/devices/executionTarget";
import { useLocale, type Locale } from "../i18n/index";
import { ComposerUtilityActions } from "./composer/ComposerUtilityActions";
import { composerCopy, type ComposerCopy } from "./composer/composerCopy";
import { workflowPillText } from "./composer/composerChoiceCopy";
import { composerSettingsSummary } from "./composer/composerSettingsSummary";
import { describeModelSelection, type ModelSelection } from "./composer/modelSelection";
import { useRunDevice } from "./composer/useRunDevice";
import type { ComposerFooterControlsProps } from "./composerFooterTypes";

function insertComposerToken(
  { composerDisabled, textareaRef, composerValue, handleComposerChange }: ComposerFooterControlsProps,
  token: string,
) {
  if (composerDisabled) {
    return;
  }

  const textarea = textareaRef.current;
  if (!textarea) {
    handleComposerChange(`${composerValue}${token}`);
    return;
  }

  const selectionStart = textarea.selectionStart ?? composerValue.length;
  const selectionEnd = textarea.selectionEnd ?? composerValue.length;
  const nextValue =
    composerValue.slice(0, selectionStart) +
    token +
    composerValue.slice(selectionEnd);
  const nextCursor = selectionStart + token.length;

  handleComposerChange(nextValue);
  window.requestAnimationFrame(() => {
    textarea.focus();
    textarea.setSelectionRange(nextCursor, nextCursor);
  });
}

function submitTitle(props: ComposerFooterControlsProps, empty: boolean, copy: ComposerCopy) {
  if (props.selectedSessionIsArchived) return copy.sendArchived;
  if (props.selectedSessionIsRunning) return copy.stop;
  if (props.sending) return copy.sending;
  if (!empty) return copy.send;
  return props.uploadingAttachments ? copy.sendUploading : copy.sendEmpty;
}

function renderSubmitButton(props: ComposerFooterControlsProps, copy: ComposerCopy) {
  const { selectedSessionIsRunning, selectedSessionIsArchived, sending, handleStop, handleSend } = props;
  const empty = !props.composerValue.trim() && props.draftAttachments.length === 0;
  return (
    <div className="composer__submit">
      <button
        type="button"
        aria-label={selectedSessionIsRunning ? copy.stop : copy.send}
        aria-busy={sending}
        title={submitTitle(props, empty, copy)}
        className={`send-button${selectedSessionIsRunning ? " send-button--stop" : ""}`}
        disabled={selectedSessionIsArchived || (!selectedSessionIsRunning && (sending || empty))}
        onClick={() =>
          void (selectedSessionIsRunning ? handleStop() : handleSend())
        }
      >
        {sending ? (
          <span className="send-button__spinner" />
        ) : selectedSessionIsRunning ? (
          <StopIcon />
        ) : (
          <SendIcon />
        )}
      </button>
    </div>
  );
}

function renderSettings(props: ComposerFooterControlsProps, deviceTarget: boolean, model: ModelSelection, workflowLabel: string) {
  const { selectedSession, selectedProjectId, projectPillLabel, composerDisabled } = props;
  return (
    <ComposerRoutingPills
      runOn={<RunOnControls sessionId={selectedSession?.id} projectId={selectedProjectId}
        workspaceName={projectPillLabel} composerDisabled={composerDisabled} />}
      hideServerOnly={deviceTarget}
      composerDisabled={composerDisabled}
      model={model}
      selectedRuntimeTargetId={props.selectedRuntimeTargetId}
      setSelectedRuntimeTargetId={props.setSelectedRuntimeTargetId}
      runtimeOptions={props.runtimeOptions}
      selectedThinkingLevel={props.selectedThinkingLevel}
      setSelectedThinkingLevel={props.setSelectedThinkingLevel}
      workflowOptions={props.workflowOptions}
      selectedWorkflowKey={props.selectedWorkflowKey}
      setSelectedWorkflowKey={props.setSelectedWorkflowKey}
      workflowPillLabel={workflowLabel}
      selectedWorkflowCapability={props.selectedWorkflowCapability}
    />
  );
}

function useSettings(props: ComposerFooterControlsProps, settingsOpen: boolean, locale: Locale) {
  const target = useExecutionTarget(props.selectedSession?.id);
  const device = useRunDevice(target);
  // With a device target the Server-only pills (runtime model, mode of work) hide.
  const deviceTarget = target.kind === "device";
  const model = describeModelSelection({
    selectedId: props.selectedRuntimeTargetId, options: props.runtimeOptions, pillLabel: props.runtimePillLabel, locale,
  });
  const workflowLabel = workflowPillText(props.workflowPillLabel, props.selectedSession?.workflowProposal, locale);
  return {
    summary: composerSettingsSummary({
      target, device, model, workflowLabel, locale, workflowOptions: props.workflowOptions,
      selectedWorkflowKey: props.selectedWorkflowKey, thinkingLevel: props.selectedThinkingLevel,
    }),
    // A device target keeps its controls mounted while folded: they check the saved model against the device's models.
    settings: settingsOpen || deviceTarget ? renderSettings(props, deviceTarget, model, workflowLabel) : null,
  };
}

export function useComposerFooterParts(props: ComposerFooterControlsProps, settingsOpen = false) {
  const locale = useLocale();
  const { summary, settings } = useSettings(props, settingsOpen, locale);
  const insertToken = (token: string) => insertComposerToken(props, token);

  const messageActions = (
    <ComposerUtilityActions
      composerDisabled={props.composerDisabled}
      uploadingAttachments={props.uploadingAttachments}
      fileInputRef={props.fileInputRef}
      sttAvailable={props.sttAvailable}
      sttListening={props.sttListening}
      startSTT={props.startSTT}
      insertComposerToken={insertToken}
    />
  );

  return { summary, settings, insertToken, messageActions, submitButton: renderSubmitButton(props, composerCopy(locale)) };
}
