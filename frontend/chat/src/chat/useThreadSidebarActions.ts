import { confirmThreadChange } from "../features/workspace/workspaceDraft";
import type { ThreadSummary } from "../chatThreadTypes";
import { buildChatSearch } from "../features/shell/appHelpers";
import { openChatId } from "./sendOwnership";
import { refreshChangedThreads, type RefreshThreadListFn } from "./threadChangeRefresh";

type ReadJsonFn = <T>(input: string, init?: RequestInit) => Promise<T>;

type LoadStateFn = (
  search?: string,
  options?: { preserveTrace?: boolean; silent?: boolean },
) => Promise<void>;

type NewThreadTarget = {
  selectedSessionId: string | null;
  selectedProjectId: string;
  selectedRuntimeTargetId: string;
  loadState: LoadStateFn;
};

type OpenThreadOptions = NewThreadTarget & {
  prepareNewThread?: () => void;
  beginComposerThreadSwitch?: (targetSessionId: string) => void;
  focusComposer?: () => void;
};

type ChangeThreadOptions = NewThreadTarget & {
  canDeleteThreads: boolean;
  readJson: ReadJsonFn;
  refreshThreadList?: RefreshThreadListFn;
};

const pushChatAddress = (search: string) => window.history.pushState({}, "", `/chat${search}`);

const newThreadSearch = ({ selectedProjectId, selectedRuntimeTargetId }: NewThreadTarget) =>
  buildChatSearch({
    newThread: true,
    projectId: selectedProjectId,
    runtimeTargetId: selectedRuntimeTargetId,
  });

function openThreadActions(options: OpenThreadOptions) {
  const { selectedSessionId, loadState, prepareNewThread, beginComposerThreadSwitch, focusComposer } = options;

  // `openAddress` runs only after the confirmation, so a caller in another area changes nothing when it is cancelled.
  const handleThreadSelect = async (
    thread: Pick<ThreadSummary, "id">,
    openAddress: (search: string) => void = pushChatAddress,
  ) => {
    if (thread.id !== selectedSessionId && !confirmThreadChange()) return;
    beginComposerThreadSwitch?.(thread.id);
    const search = buildChatSearch({ sessionId: thread.id });
    openAddress(search);
    await loadState(search, { preserveTrace: true });
  };

  const handleNewThread = async () => {
    const search = newThreadSearch(options);
    if (!selectedSessionId && window.location.search === search) {
      // Already on this unsent draft: "New chat" returns to it, it never opens a second one.
      focusComposer?.();
      return;
    }
    if (!confirmThreadChange()) return;
    prepareNewThread?.();
    beginComposerThreadSwitch?.("");
    window.history.pushState({}, "", `/chat${search}`);
    await loadState(search);
    focusComposer?.();
  };

  return { handleThreadSelect, handleNewThread };
}

function changeThreadActions(options: ChangeThreadOptions) {
  const { selectedSessionId, canDeleteThreads, readJson, loadState, refreshThreadList } = options;
  const refreshAfter = (thread: ThreadSummary) =>
    refreshChangedThreads({ loadState, refreshThreadList, shownId: selectedSessionId, changedIds: [thread.id] });

  const handlePinThread = async (thread: ThreadSummary) => {
    await readJson<{ ok: boolean }>(
      `/chat/api/sessions/${thread.id}/${thread.isPinned ? "unpin" : "pin"}`,
      {
        method: "POST",
        body: JSON.stringify({}),
      },
    );
    await refreshAfter(thread);
  };

  /** Inline rename from the row: saves the title in place and never opens the chat. */
  const handleRenameThread = async (thread: ThreadSummary, title: string) => {
    const clean = title.trim();
    if (!clean || clean === thread.title) {
      return;
    }
    await readJson<unknown>(`/chat/api/sessions/${thread.id}/rename`, {
      method: "POST",
      body: JSON.stringify({ title: clean }),
    });
    await refreshAfter(thread);
  };

  const handleDeleteThread = async (thread: ThreadSummary) => {
    if (!canDeleteThreads) {
      return;
    }
    await readJson<{ ok: boolean }>(`/chat/api/sessions/${thread.id}`, {
      method: "DELETE",
    });
    if (openChatId(selectedSessionId) === thread.id) {
      const search = newThreadSearch(options);
      window.history.replaceState({}, "", `/chat${search}`);
      await loadState(search);
      return;
    }
    await refreshAfter(thread);
  };

  return { handlePinThread, handleRenameThread, handleDeleteThread };
}

const handleExportThread = (thread: ThreadSummary) => {
  window.open(
    `/chat/api/sessions/${thread.id}/export.pdf`,
    "_blank",
    "noopener,noreferrer",
  );
};

const handleExportAnalysisThread = (thread: ThreadSummary) => {
  window.open(
    `/chat/api/sessions/${thread.id}/export.analysis.json`,
    "_blank",
    "noopener,noreferrer",
  );
};

export function useThreadSidebarActions(options: OpenThreadOptions & ChangeThreadOptions) {
  return {
    ...openThreadActions(options),
    ...changeThreadActions(options),
    handleExportThread,
    handleExportAnalysisThread,
  };
}
