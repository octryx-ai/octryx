// State of one sidebar thread group: open parents, group open, row menu, inline rename, long press and paging.
import { useEffect, useMemo, useRef, useState, type Dispatch, type SetStateAction } from "react";

import type { ThreadGroup, ThreadSummary } from "../chatThreadTypes";
import { sectionThreads } from "./threadTime";
import { countThreadTree, threadTreeContainsSelected, type ThreadActionHandler } from "./threadGroupRowHandlers";

/** The ids from the top-level chat down to the selected one; empty when none is selected. */
function pathToSelected(threads: ThreadSummary[]): string[] {
  for (const thread of threads) {
    if (thread.isSelected) {
      return [thread.id];
    }
    const below = pathToSelected(thread.subThreads ?? []);
    if (below.length) {
      return [thread.id, ...below];
    }
  }
  return [];
}

/** Reveals a chat once when it becomes the selected one; a refresh keeps what the user folded since. */
function useRevealSelected(
  sessions: ThreadSummary[],
  searching: boolean,
  setGroupOpen: Dispatch<SetStateAction<boolean>>,
  setExpandedParents: Dispatch<SetStateAction<Record<string, boolean>>>,
) {
  const revealedId = useRef<string | null>(null);
  useEffect(() => {
    const path = pathToSelected(sessions);
    const selectedId = path.at(-1) ?? null;
    // A search can leave the selected chat out: that is no selection change.
    if (selectedId === revealedId.current || (!selectedId && searching)) {
      return;
    }
    revealedId.current = selectedId;
    if (!selectedId) {
      return;
    }
    setGroupOpen(true);
    const parents = path.slice(0, -1).map((id) => [id, true] as const);
    if (parents.length) {
      setExpandedParents((current) => ({ ...current, ...Object.fromEntries(parents) }));
    }
  }, [sessions, searching, setGroupOpen, setExpandedParents]);
}

export function useThreadGroupSectionState(
  group: ThreadGroup,
  onDraftSelect: (() => void) | undefined,
  searching = false,
) {
  const [expandedParents, setExpandedParents] = useState<
    Record<string, boolean>
  >({});
  const [groupOpen, setGroupOpen] = useState(
    () =>
      Boolean(onDraftSelect) ||
      group.sessions.some((thread) => threadTreeContainsSelected(thread)),
  );
  const [openMenuThreadId, setOpenMenuThreadId] = useState<string | null>(null);
  const [renamingThreadId, setRenamingThreadId] = useState<string | null>(null);
  const menuTriggers = useRef<Record<string, HTMLButtonElement | null>>({});
  // Long-press on touch starts selection with the row; the click that follows must not toggle it off.
  const longPress = useRef<{ timer: number | null; fired: boolean }>({ timer: null, fired: false });
  const [loadingMore, setLoadingMore] = useState(false);
  const groupThreadCount = useMemo(
    () => group.totalThreadCount ?? countThreadTree(group.sessions),
    [group.sessions, group.totalThreadCount],
  );
  const sections = useMemo(() => sectionThreads(group.sessions), [group.sessions]);

  useRevealSelected(group.sessions, searching, setGroupOpen, setExpandedParents);

  const hasDraft = Boolean(onDraftSelect);
  useEffect(() => {
    if (hasDraft) {
      setGroupOpen(true);
    }
  }, [hasDraft]);

  useEffect(() => {
    if (!openMenuThreadId) {
      return;
    }
    const close = () => setOpenMenuThreadId(null);
    window.addEventListener("click", close);
    return () => window.removeEventListener("click", close);
  }, [openMenuThreadId]);

  return {
    expandedParents, setExpandedParents, groupOpen, setGroupOpen, openMenuThreadId, setOpenMenuThreadId,
    renamingThreadId, setRenamingThreadId, menuTriggers, longPress, loadingMore, setLoadingMore, groupThreadCount,
    sections,
  };
}

type GroupState = ReturnType<typeof useThreadGroupSectionState>;

// Opening a parent row, running a row menu action, and loading the next page of the group.
export function createThreadGroupActions(state: GroupState, onLoadMore: (() => void | Promise<void>) | undefined) {
  const { setExpandedParents, setOpenMenuThreadId, loadingMore, setLoadingMore } = state;
  const toggleParent = (threadId: string, expanded: boolean) => {
    setExpandedParents((current) => ({ ...current, [threadId]: !expanded }));
  };

  const runAction = async (
    thread: ThreadSummary,
    action: ThreadActionHandler,
  ) => {
    setOpenMenuThreadId(null);
    await action(thread);
  };

  const handleLoadMore = async () => {
    if (!onLoadMore || loadingMore) {
      return;
    }
    setLoadingMore(true);
    try {
      await onLoadMore();
    } finally {
      setLoadingMore(false);
    }
  };
  return { toggleParent, runAction, handleLoadMore };
}
