import type { ChatState } from "../types";
import { markOpen, mergeThreadGroupPages } from "./threadGroupPages";

type StateMerge = {
  nextState: ChatState;
  previousState: ChatState | null;
};

// An option list the answer leaves out or sends empty keeps the one already loaded.
function filledList<T>(next: T[] | null | undefined, previous: T[] | null | undefined): T[] {
  return next && next.length > 0 ? next : (previous ?? []);
}

function isSameSession({ nextState, previousState }: StateMerge): boolean {
  const nextSessionId = nextState.selectedSession?.id || null;
  return Boolean(nextSessionId) && nextSessionId === (previousState?.selectedSession?.id || null);
}

function mergeThreadGroups({ nextState, previousState }: StateMerge) {
  const nextSessionId = nextState.selectedSession?.id || null;
  const currentSessionId = previousState?.selectedSession?.id || null;
  const groups = mergeThreadGroupPages(previousState?.activeThreadGroups, nextState.activeThreadGroups);
  if (nextState.selectedSession !== undefined && (nextSessionId !== currentSessionId || nextState.activeThreadGroups)) {
    return groups.map((group) => ({ ...group, sessions: markOpen(group.sessions, nextSessionId) }));
  }
  return groups;
}

// The selected chat's messages: older pages loaded before survive an answer that carries only the newest page.
function mergeSelectedMessages(
  { nextState, previousState }: StateMerge,
  sameSession: boolean,
): Pick<ChatState, "selectedMessages" | "selectedMessagesHasMore"> {
  const nextSelectedMessages = nextState.selectedMessages ?? [];
  const currentSelectedMessages = previousState?.selectedMessages ?? [];
  const nextSelectedMessageIds = new Set(
    nextSelectedMessages.map((message) => message.id),
  );
  const preservedOlderMessages =
    sameSession && currentSelectedMessages.length > nextSelectedMessages.length
      ? currentSelectedMessages.filter(
          (message) => !nextSelectedMessageIds.has(message.id),
        )
      : [];
  return {
    selectedMessages:
      nextState.selectedMessages !== undefined
        ? [...preservedOlderMessages, ...nextSelectedMessages]
        : currentSelectedMessages,
    selectedMessagesHasMore:
      nextState.selectedMessagesHasMore !== undefined
        ? preservedOlderMessages.length > 0
          ? (previousState?.selectedMessagesHasMore ??
            nextState.selectedMessagesHasMore)
          : nextState.selectedMessagesHasMore
        : sameSession
          ? (previousState?.selectedMessagesHasMore ?? false)
          : false,
  };
}

export function mergeBootstrapState({
  nextState,
  previousState,
}: {
  nextState: ChatState;
  previousState: ChatState | null;
}): ChatState {
  const merge = { nextState, previousState };
  const sameSession = isSameSession(merge);
  return {
    ...(previousState ?? ({} as ChatState)),
    ...nextState,
    // Session-scoped: a response without guidance must not keep another session's.
    chatAgentGuidance: nextState.chatAgentGuidance ?? null,
    // null: the answer does not include the list (an acknowledgement); [] clears it.
    activeThreadGroups: mergeThreadGroups(merge),
    archivedThreads:
      nextState.archivedThreads != null
        ? nextState.archivedThreads
        : (previousState?.archivedThreads ?? []),
    archivedThreadCount:
      nextState.archivedThreadCount != null
        ? nextState.archivedThreadCount
        : (previousState?.archivedThreadCount ?? 0),
    runtimeOptions: filledList(nextState.runtimeOptions, previousState?.runtimeOptions),
    projects: filledList(nextState.projects, previousState?.projects),
    agentOptions: filledList(nextState.agentOptions, previousState?.agentOptions),
    agentGroups: filledList(nextState.agentGroups, previousState?.agentGroups),
    agentModes: filledList(nextState.agentModes, previousState?.agentModes),
    ...mergeSelectedMessages(merge, sameSession),
    selectedWorkspace:
      nextState.selectedWorkspace !== undefined
        ? nextState.selectedWorkspace
        : sameSession
          ? (previousState?.selectedWorkspace ?? null)
          : null,
  };
}
