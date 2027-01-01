// Retry handlers of a chat session: send a prompt again, or rerun from a message, tool step, approval or change preview.
import { getLocale } from "../i18n/localeStore";
import type { ChatState } from "../types";
import { buildChatSearch } from "../features/shell/appHelpers";
import { readJson } from "../features/api/chatApiClient";
import { trackSendOwnership } from "./sendOwnership";
import type { UseSessionActionsArgs } from "./useSessionActions.types";

type RetryRequest = {
  endpoint: string;
  prompt: string;
  errorMessage: string;
};

async function runRetryFrom(args: UseSessionActionsArgs, { endpoint, prompt, errorMessage }: RetryRequest) {
  const { selectedSession, setSending, setError, setPendingPrompt } = args;
  if (!selectedSession || args.sending) {
    return;
  }
  // A rewind may delete the message being edited.
  if (args.editingMessage) {
    setError(getLocale() === "de"
      ? "Schliesse die Bearbeitung ab oder brich sie ab, bevor du von hier aus neu startest."
      : "Finish or cancel your edit before retrying from here.");
    return;
  }
  setSending(true);
  setPendingPrompt(prompt);
  setError(null);
  args.setGenerateTaskResult(null);
  const stillShown = trackSendOwnership(selectedSession.id, args.ownsDraft);
  try {
    const nextState = await readJson<ChatState>(endpoint, {
      method: "POST",
      body: JSON.stringify({ prompt }),
    });
    if (!stillShown()) {
      args.refreshThreadList?.();
      return;
    }
    const search = buildChatSearch({
      sessionId: nextState.selectedSession?.id ?? selectedSession.id,
    });
    args.applyState(nextState, search, { preserveTrace: true });
  } catch (retryError) {
    setError(retryError instanceof Error ? retryError.message : errorMessage);
  } finally {
    setSending(false);
    setPendingPrompt(null);
  }
}

export function createSessionRetryHandlers(args: UseSessionActionsArgs) {
  const { selectedSession, handleSend } = args;
  const sessionPath = `/chat/api/sessions/${selectedSession?.id || ""}`;

  // A retry never sends the composer's text, so an open edit stays open and keeps the unsent text it replaced.
  const handleRetryPrompt = async (prompt: string) => {
    await handleSend(prompt);
  };

  const handleRetryFromMessage = async (messageId: string, prompt: string) => {
    await runRetryFrom(args, {
      endpoint: `${sessionPath}/messages/${messageId}/rerun`,
      prompt,
      errorMessage: "Failed to retry from this point",
    });
  };

  const handleRetryFromToolEvent = async (toolCallId: string, prompt: string) => {
    await runRetryFrom(args, {
      endpoint: `${sessionPath}/tool-calls/${toolCallId}/rerun`,
      prompt,
      errorMessage: "Failed to retry from this tool step",
    });
  };

  const handleRetryFromApproval = async (approvalId: string, prompt: string) => {
    await runRetryFrom(args, {
      endpoint: `${sessionPath}/approvals/${approvalId}/rerun`,
      prompt,
      errorMessage: "Failed to retry from this approval",
    });
  };

  const handleRetryFromChangePreview = async (previewId: string, prompt: string) => {
    await runRetryFrom(args, {
      endpoint: `${sessionPath}/change-previews/${previewId}/rerun`,
      prompt,
      errorMessage: "Failed to retry from this change preview",
    });
  };

  return {
    handleRetryPrompt,
    handleRetryFromMessage,
    handleRetryFromToolEvent,
    handleRetryFromApproval,
    handleRetryFromChangePreview,
  };
}
