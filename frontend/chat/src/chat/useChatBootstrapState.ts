import { useEffect, useRef } from "react";

import type { ChatState } from "../types";
import type { TurnTrace } from "../chatThreadTypes";
import { chatApiPath, readJson } from "../features/api/chatApiClient";
import { workspaceAreaFromSearch } from "../features/navigation/areaNavigation";
import { applyLoadedChatState } from "./chatBootstrapApply";
import { loadChatState } from "./chatBootstrapLoad";
import { createStateLoadSequence, supersedeStateLoads } from "./stateLoadSequence";
import type { ChatBootstrapStateArgs, LoadOptions } from "./chatBootstrapTypes";

async function loadTurnTrace(traceId: string) {
  if (!traceId) {
    return null;
  }
  return readJson<TurnTrace>(
    chatApiPath(`/turn-traces/${encodeURIComponent(traceId)}`),
  );
}

export function useChatBootstrapState(args: ChatBootstrapStateArgs) {
  const loadSequence = useRef(createStateLoadSequence()).current;
  // The chat whose turn ended and whose row in the chat list still needs the full bootstrap (sessionOnly refreshes).
  const listRefreshFor = useRef<string | null>(null);
  // Speech (read aloud) is admin-only on the server, its config too: only an admin asks for it, once (no 403 for others).
  const ttsRequested = useRef(false);
  const hasState = useRef(false);
  hasState.current = Boolean(args.chatState);

  const applyLoadedState = (
    nextState: ChatState,
    search?: string,
    options?: LoadOptions,
  ) => applyLoadedChatState({ ...args, ttsRequested }, nextState, search, options);

  // A state applied from outside a load is newer than every load still running.
  const applyState = (
    nextState: ChatState,
    search?: string,
    options?: LoadOptions,
  ) => {
    supersedeStateLoads(loadSequence);
    applyLoadedState(nextState, search, options);
  };

  function loadState(
    search = window.location.search,
    options?: LoadOptions,
  ): Promise<void> {
    return loadChatState(
      { ...args, loadSequence, listRefreshFor, applyLoadedState, reload: loadState },
      search,
      options,
    );
  }

  useEffect(() => {
    void loadState(window.location.search);
    const onPopState = () => {
      // Back to another area names no chat: loading that address would replace the open chat with a new one.
      if (hasState.current && workspaceAreaFromSearch(window.location.search) !== "chat") return;
      void loadState(window.location.search, { preserveTrace: true });
    };
    window.addEventListener("popstate", onPopState);
    return () => {
      window.removeEventListener("popstate", onPopState);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  return { applyState, loadState, loadTurnTrace };
}
