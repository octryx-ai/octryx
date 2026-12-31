// Send and workflow-decision actions of the chat composer, as plain functions over the hook's inputs.
import type { Dispatch, MutableRefObject, SetStateAction } from "react";

import type { ChatState } from "../types";
import type { SelectedSession } from "../chatThreadTypes";
import type { DraftAttachment } from "./useComposerInteractions.types";
import { buildChatSearch } from "../features/shell/appHelpers";
import { readJson } from "../features/api/chatApiClient";
import { buildChatSendBody, type MessageSendOptions } from "../features/composer/chatSendPayload";
import { claimSend, draftSendKey, releaseSend, type SendGuard } from "./chatSendGuard";
import { trackSendOwnership } from "./sendOwnership";
import type { EditingMessage } from "./storedMessageEdit";
import {
  adoptNewThreadTarget, readExecutionTarget, setExecutionTarget, spendModelPick,
} from "../features/devices/executionTarget";
import { postProposalAnswer } from "./workflowProposalAnswer";
import { isGenerateCommand, runGenerateCommand, type GenerateTaskResult } from "./chatGenerateCommands";
import type { buildWorkflowProposalDecision } from "./run/workflowDecisionSend";

type LoadOptions = {
  preserveTrace?: boolean;
  silent?: boolean;
};

export type MessageSendArgs = {
  composerValue: string;
  setComposerValue: Dispatch<SetStateAction<string>>;
  draftAttachments: DraftAttachment[];
  setDraftAttachments: Dispatch<SetStateAction<DraftAttachment[]>>;
  editingMessage: EditingMessage | null;
  setEditingMessage: Dispatch<SetStateAction<EditingMessage | null>>;
  selectedSession: SelectedSession | null;
  selectedProjectId: string;
  selectedRuntimeTargetId: string;
  selectedThinkingLevel: string;
  selectedAgentId: string;
  selectedWorkflowKey: string;
  routingOverridesEnabled: boolean;
  sending: boolean;
  setSending: Dispatch<SetStateAction<boolean>>;
  setPendingPrompt: Dispatch<SetStateAction<string | null>>;
  setError: Dispatch<SetStateAction<string | null>>;
  setGenerateTaskResult: Dispatch<SetStateAction<GenerateTaskResult>>;
  composerHistory: string[];
  setComposerHistory: Dispatch<SetStateAction<string[]>>;
  setComposerHistoryIndex: Dispatch<SetStateAction<number>>;
  composerNavigationDraftRef: MutableRefObject<string>;
  composerDraftKey: string;
  chatHistoryStorageKey: string;
  applyState: (
    nextState: ChatState,
    search?: string,
    options?: LoadOptions,
  ) => void;
  /** Held in a ref by the caller: survives re-renders, claimed synchronously. */
  sendGuard: SendGuard;
  /** False once the composer shows another chat or workspace than when the send started. */
  ownsDraft?: () => boolean;
  /** Updates the chat lists only, for an answer whose chat is no longer shown. */
  refreshThreadList?: () => void;
};

export type WorkflowProposalDecision = NonNullable<ReturnType<typeof buildWorkflowProposalDecision>>;

function persistComposerHistory(args: MessageSendArgs, nextHistory: string[]) {
  args.setComposerHistory(nextHistory);
  window.localStorage.setItem(
    args.chatHistoryStorageKey,
    JSON.stringify(nextHistory.slice(0, 50)),
  );
}

function rememberSubmittedPrompt(args: MessageSendArgs, prompt: string) {
  const trimmed = prompt.trim();
  if (!trimmed) {
    return;
  }
  const nextHistory = [
    trimmed,
    ...args.composerHistory.filter((entry) => entry !== trimmed),
  ].slice(0, 50);
  persistComposerHistory(args, nextHistory);
  args.setComposerHistoryIndex(-1);
  args.composerNavigationDraftRef.current = "";
  window.localStorage.removeItem(args.composerDraftKey);
}

function withAttachments(prompt: string, draftAttachments: DraftAttachment[]): string {
  return draftAttachments.length > 0
    ? `${prompt}\n\nAttached workspace files:\n${draftAttachments
        .map(
          (file) =>
            `- ${file.relativePath} | path: ${file.path} (${file.mediaType}, ${file.sizeBytes} bytes)`,
        )
        .join(
          "\n",
        )}\nUse ingest_document_source for PDFs, Office files, images, and large documents before answering questions about them.`
    : prompt;
}

async function postMessage(
  args: MessageSendArgs,
  promptWithAttachments: string,
  overridePrompt?: string,
  sendOptions?: MessageSendOptions,
): Promise<ChatState> {
  const { editingMessage, selectedSession, sendGuard } = args;
  if (editingMessage && selectedSession && !overridePrompt) {
    return readJson<ChatState>(
      `/chat/api/sessions/${selectedSession.id}/messages/${editingMessage.id}/rerun`,
      { method: "POST", body: JSON.stringify({ prompt: promptWithAttachments }) },
    );
  }
  const executionTarget = readExecutionTarget(selectedSession?.id);
  const payload = buildChatSendBody(
    promptWithAttachments,
    {
      sessionId: selectedSession?.id ?? "",
      projectId: args.selectedProjectId,
      runtimeTargetId: args.selectedRuntimeTargetId,
      thinkingLevel: args.selectedThinkingLevel,
      routingOverridesEnabled: args.routingOverridesEnabled,
      agentId: args.selectedAgentId,
      workflowKey: args.selectedWorkflowKey,
      executionTarget,
    },
    sendOptions,
  );
  const body = { ...payload, idempotency_key: draftSendKey(sendGuard, JSON.stringify(payload)) };
  const nextState = await readJson<ChatState>("/chat/api/send", { method: "POST", body: JSON.stringify(body) });
  spendModelPick(selectedSession?.id, executionTarget);
  return nextState;
}

function startSend(args: MessageSendArgs, prompt: string, fromComposer: boolean): boolean {
  if (!claimSend(args.sendGuard)) {
    return false;
  }
  args.setSending(true);
  args.setPendingPrompt(prompt);
  if (fromComposer) args.setComposerValue("");
  args.setError(null);
  args.setGenerateTaskResult(null);
  return true;
}

function endSending(args: MessageSendArgs) {
  args.setSending(false);
  args.setPendingPrompt(null);
}

// Only what was sent: files added or an edit opened while the send was running stay.
function clearSentDraft(args: MessageSendArgs, sentFiles: DraftAttachment[], shown: boolean) {
  args.setDraftAttachments((files) => files.filter((file) => !sentFiles.includes(file)));
  args.setEditingMessage((edit) => (edit === args.editingMessage ? null : edit));
  // The text the sent edit took the place of returns, unless something newer was written meanwhile.
  const draft = args.editingMessage?.replacedDraft;
  if (!draft) return;
  if (shown) args.setComposerValue((current) => current || draft);
  if (!window.localStorage.getItem(args.composerDraftKey)) window.localStorage.setItem(args.composerDraftKey, draft);
}

// Attachments and the edited message were never cleared, so they are still in their chat for the retry.
function failSend(args: MessageSendArgs, sendError: unknown, rawPrompt: string | null, stillShown: () => boolean) {
  releaseSend(args.sendGuard, { delivered: false });
  endSending(args);
  args.setError(
    sendError instanceof Error
      ? sendError.message
      : "Failed to send message",
  );
  if (rawPrompt === null) return;
  if (stillShown()) args.setComposerValue(rawPrompt);
  window.localStorage.setItem(args.composerDraftKey, rawPrompt);
}

export async function sendMessage(
  args: MessageSendArgs,
  overridePrompt?: string,
  sendOptions?: MessageSendOptions,
) {
  const { selectedSession, sendGuard } = args;
  const fromComposer = overridePrompt === undefined;
  const draftAttachments = fromComposer ? args.draftAttachments : [];
  const rawPrompt = overridePrompt ?? args.composerValue.trim();
  const prompt =
    rawPrompt ||
    (draftAttachments.length > 0
      ? "Please inspect the attached files and help with them."
      : "");
  if (!prompt || args.sending) {
    return;
  }

  if (isGenerateCommand(prompt)) {
    const { setSending, setComposerValue, setError, setGenerateTaskResult } = args;
    await runGenerateCommand(prompt, {
      selectedSession, setSending, setComposerValue, setError, setGenerateTaskResult,
    });
    return;
  }

  if (!startSend(args, prompt, fromComposer)) {
    return;
  }
  const promptWithAttachments = withAttachments(prompt, draftAttachments);
  if (fromComposer) rememberSubmittedPrompt(args, prompt);
  const stillShown = trackSendOwnership(selectedSession?.id, args.ownsDraft);
  const sentTarget = readExecutionTarget(selectedSession?.id);

  try {
    const nextState = await postMessage(args, promptWithAttachments, overridePrompt, sendOptions);
    releaseSend(sendGuard, { delivered: true });
    if (!stillShown()) {
      endSending(args);
      if (fromComposer && (draftAttachments.length > 0 || args.editingMessage)) clearSentDraft(args, draftAttachments, false);
      // The created chat keeps its device; the pick of the new chat now on screen is not taken over.
      const createdId = selectedSession ? null : nextState.selectedSession?.id;
      if (createdId && sentTarget.kind === "device") setExecutionTarget(createdId, { ...sentTarget, modelChosen: false });
      args.refreshThreadList?.();
      return;
    }
    const search = buildChatSearch({
      sessionId: nextState.selectedSession?.id ?? null,
    });
    args.applyState(nextState, search, { preserveTrace: true });
    if (!selectedSession) adoptNewThreadTarget(nextState.selectedSession?.id);
    endSending(args);
    // A retry or workflow choice sent its own prompt: an open edit and the unsent text it replaced stay.
    if (fromComposer) clearSentDraft(args, draftAttachments, true);
  } catch (sendError) {
    failSend(args, sendError, fromComposer ? rawPrompt : null, stillShown);
  }
}

// The server records the answer before it re-sends the message, so a
// repeated click is answered with the current state and never runs twice.
// "Other workflow…" is answered on its own picker: its refusal is thrown
// back in words (422, 409) instead of the chat's error line.
export async function answerWorkflowProposal(
  args: MessageSendArgs,
  decision: WorkflowProposalDecision,
  inline = false,
) {
  const { setSending, setError } = args;
  // Answered on its own card: no re-sent turn follows, and a refusal goes back to that card.
  const onCard = inline || decision.body.decision === "other";
  if (args.sending) {
    if (onCard) throw new Error("Wait until the chat has finished sending.");
    return;
  }
  setSending(true);
  setError(null);
  const stillShown = trackSendOwnership(args.selectedSession?.id, args.ownsDraft);
  try {
    const nextState = await postProposalAnswer(decision.path, decision.body);
    if (!stillShown()) {
      setSending(false);
      args.refreshThreadList?.();
      return;
    }
    const search = buildChatSearch({
      sessionId: nextState.selectedSession?.id ?? null,
    });
    args.applyState(nextState, search, { preserveTrace: true });
    setSending(false);
  } catch (decisionError) {
    setSending(false);
    const message = decisionError instanceof Error
      ? decisionError.message
      : "Failed to answer the workflow suggestion";
    if (onCard) throw new Error(message);
    setError(message);
  }
}
