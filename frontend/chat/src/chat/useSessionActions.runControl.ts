// Stop and continue handlers of a chat session. Stop takes the coordinator path when it applies, else the session
// endpoint; a failed coordinator status request is shown to the user and never switches to the session endpoint.
import type { ChatState } from "../types";
import type { CoordinatorStateContract } from "../chatCoordinatorTypes";
import { buildChatSearch } from "../features/shell/appHelpers";
import { readJson } from "../features/api/chatApiClient";
import {
  applySessionCoordinatorStop,
  describeCoordinatorStopBlockedState,
  loadSessionCoordinatorStatus,
  shouldUseCoordinatorStop,
} from "./sessionCoordinatorClient";
import type { UseSessionActionsArgs } from "./useSessionActions.types";

type StillShown = () => boolean;

// Applies a coordinator stop and reloads the coordinator's root session while the chat is still shown.
async function stopThroughCoordinator(
  { setSending, setError, loadState, refreshThreadList }: UseSessionActionsArgs,
  sessionId: string,
  stillShown: StillShown,
) {
  setSending(true);
  try {
    const controlResponse = await applySessionCoordinatorStop(sessionId);
    if (!stillShown()) {
      refreshThreadList?.();
      return;
    }
    const search = buildChatSearch({
      sessionId: controlResponse.contract.root_session_id || sessionId,
    });
    await loadState(search, { preserveTrace: true });
  } catch (controlError) {
    setError(controlError instanceof Error ? controlError.message : "Failed to stop coordinator session");
  } finally {
    setSending(false);
  }
}

// Loads the coordinator contract; on failure shows the server's error and returns null.
async function loadCoordinatorContract(
  { setError }: UseSessionActionsArgs,
  sessionId: string,
): Promise<CoordinatorStateContract | null> {
  try {
    return await loadSessionCoordinatorStatus(sessionId);
  } catch (statusError) {
    setError(
      statusError instanceof Error
        ? statusError.message
        : "Failed to load coordinator status",
    );
    return null;
  }
}

async function stopThroughSession(
  { setError, applyState, refreshThreadList }: UseSessionActionsArgs,
  sessionId: string,
  stillShown: StillShown,
) {
  try {
    const nextState = await readJson<ChatState>(
      `/chat/api/sessions/${sessionId}/stop`,
      {
        method: "POST",
        body: JSON.stringify({}),
      },
    );
    if (!stillShown()) {
      refreshThreadList?.();
      return;
    }
    const search = buildChatSearch({
      sessionId: nextState.selectedSession?.id ?? null,
    });
    applyState(nextState, search, { preserveTrace: true });
  } catch (stopError) {
    setError(
      stopError instanceof Error
        ? stopError.message
        : "Failed to stop thread",
    );
  }
}

async function continueThroughSession(
  {
    selectedRuntimeTargetId,
    selectedThinkingLevel,
    setSending,
    setError,
    applyState,
    refreshThreadList,
  }: UseSessionActionsArgs,
  sessionId: string,
  stillShown: StillShown,
) {
  setSending(true);
  try {
    const nextState = await readJson<ChatState>(
      `/chat/api/sessions/${sessionId}/continue`,
      {
        method: "POST",
        body: JSON.stringify({
          runtime_target_id: selectedRuntimeTargetId,
          thinking_level: selectedThinkingLevel,
        }),
      },
    );
    if (!stillShown()) {
      refreshThreadList?.();
      return;
    }
    const search = buildChatSearch({
      sessionId: nextState.selectedSession?.id ?? sessionId,
      projectId: nextState.selectedProjectId,
      runtimeTargetId: nextState.selectedRuntimeTargetId,
      agentId: nextState.selectedAgentId,
      agentType: nextState.selectedAgentType,
    });
    applyState(nextState, search);
  } catch (continueError) {
    setError(
      continueError instanceof Error
        ? continueError.message
        : "Failed to continue thread",
    );
  } finally {
    setSending(false);
  }
}

async function stopSession(args: UseSessionActionsArgs, stillShown: StillShown) {
  const { selectedSession, selectedSessionIsRunning, setError } = args;
  if (!selectedSession || !selectedSessionIsRunning) {
    return;
  }
  setError(null);
  const coordinatorContract = await loadCoordinatorContract(args, selectedSession.id);
  if (!coordinatorContract) {
    return;
  }
  if (shouldUseCoordinatorStop(coordinatorContract, selectedSession.id)) {
    if (!coordinatorContract.can_stop) {
      setError(describeCoordinatorStopBlockedState(coordinatorContract));
      return;
    }
    await stopThroughCoordinator(args, selectedSession.id, stillShown);
    return;
  }
  await stopThroughSession(args, selectedSession.id, stillShown);
}

async function continueSession(args: UseSessionActionsArgs, stillShown: StillShown) {
  const { selectedSession, selectedSessionIsRunning, selectedSessionIsArchived, setError } = args;
  if (
    !selectedSession ||
    selectedSessionIsRunning ||
    selectedSessionIsArchived
  ) {
    return;
  }
  setError(null);
  await continueThroughSession(args, selectedSession.id, stillShown);
}

// `trackShown` starts at the click and tells later whether the chat is still on screen.
export function createSessionRunControlHandlers(
  args: UseSessionActionsArgs,
  trackShown: () => StillShown = () => () => true,
) {
  const handleStop = async () => stopSession(args, trackShown());
  const handleContinue = async () => continueSession(args, trackShown());
  return { handleStop, handleContinue };
}
