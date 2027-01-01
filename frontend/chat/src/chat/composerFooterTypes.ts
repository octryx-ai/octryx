// The part of the composer's props that its footer and the footer's parts read.
import type { ChatLayoutMode } from "./responsive/chatLayoutBreakpoints";
import type { ComposerShellProps } from "./composerShellTypes";

export type ComposerFooterControlsProps = Pick<
  ComposerShellProps,
  | "composerDisabled"
  | "uploadingAttachments"
  | "fileInputRef"
  | "runtimePillLabel"
  | "selectedRuntimeTargetId"
  | "setSelectedRuntimeTargetId"
  | "runtimeOptions"
  | "projectPillLabel"
  | "selectedProjectId"
  | "selectedThinkingLevel"
  | "setSelectedThinkingLevel"
  | "workflowOptions"
  | "selectedWorkflowKey"
  | "setSelectedWorkflowKey"
  | "workflowPillLabel"
  | "selectedWorkflowCapability"
  | "sttAvailable"
  | "sttListening"
  | "startSTT"
  | "selectedSession"
  | "showCanvas"
  | "openCanvas"
  | "ttsEnabled"
  | "selectedSessionIsRunning"
  | "selectedSessionIsArchived"
  | "sending"
  | "composerValue"
  | "draftAttachments"
  | "textareaRef"
  | "handleComposerChange"
  | "handleStop"
  | "handleSend"
> & {
  layoutMode: ChatLayoutMode;
};
