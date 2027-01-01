// Refreshes the chat lists only: the open chat, its workspace, the address and the composer stay as they are.
import type { Dispatch, SetStateAction } from "react";

import type { ChatState } from "../types";
import { chatApiPath, readJson } from "../features/api/chatApiClient";
import { openChatId } from "./sendOwnership";
import { markOpen, mergeThreadGroupPages } from "./threadGroupPages";

let lastStarted = 0;
let lastApplied = 0;

export async function refreshThreadList(setChatState: Dispatch<SetStateAction<ChatState | null>>): Promise<void> {
  lastStarted += 1;
  const ticket = lastStarted;
  let next: ChatState;
  try {
    next = await readJson<ChatState>(chatApiPath(`/bootstrap${window.location.search}`));
  } catch {
    // The change was delivered; the list catches up with the next load.
    return;
  }
  if (ticket < lastApplied) return;
  lastApplied = ticket;
  setChatState((current) => {
    if (!current || current.currentUser?.id !== next.currentUser?.id) return current;
    const openId = openChatId(current.selectedSession?.id);
    return {
      ...current,
      activeThreadGroups: mergeThreadGroupPages(current.activeThreadGroups, next.activeThreadGroups)
        .map((group) => ({ ...group, sessions: markOpen(group.sessions, openId) })),
      archivedThreads: next.archivedThreads ?? current.archivedThreads,
      archivedThreadCount: next.archivedThreadCount ?? current.archivedThreadCount,
    };
  });
}
