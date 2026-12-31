// The prompts the signed-in user sent before, for the composer's arrow keys.
import { useCallback, useLayoutEffect, useState } from "react";
import type { SetStateAction } from "react";

import { composerHistoryKey, readComposerHistory } from "./composerStorage";

const NO_HISTORY: string[] = [];

export function useComposerHistory(userId: string | null | undefined) {
  const chatHistoryStorageKey = composerHistoryKey(userId);
  // Entries are held with their key, so a user change never renders the previous user's prompts.
  const [held, setHeld] = useState({ key: "", entries: NO_HISTORY });

  useLayoutEffect(() => {
    setHeld({ key: chatHistoryStorageKey, entries: readComposerHistory(chatHistoryStorageKey) });
  }, [chatHistoryStorageKey]);

  const setComposerHistory = useCallback((update: SetStateAction<string[]>) => {
    setHeld((current) => {
      if (current.key !== chatHistoryStorageKey) return current;
      return { key: current.key, entries: typeof update === "function" ? update(current.entries) : update };
    });
  }, [chatHistoryStorageKey]);

  const composerHistory = held.key === chatHistoryStorageKey ? held.entries : NO_HISTORY;
  return { chatHistoryStorageKey, composerHistory, setComposerHistory };
}
