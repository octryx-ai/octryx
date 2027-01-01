// After chats of the list changed: the open chat reloads only when it is one of them, otherwise only the list does.
import { openChatId } from "./sendOwnership";

export type RefreshThreadListFn = () => void | Promise<void>;

export async function refreshChangedThreads({
  loadState,
  refreshThreadList,
  shownId,
  changedIds,
}: {
  loadState: (search?: string, options?: { preserveTrace?: boolean; silent?: boolean }) => Promise<void>;
  refreshThreadList?: RefreshThreadListFn;
  shownId: string | null | undefined;
  changedIds: string[];
}): Promise<void> {
  const openId = openChatId(shownId);
  if (refreshThreadList && !(openId && changedIds.includes(openId))) {
    await refreshThreadList();
    return;
  }
  await loadState(window.location.search, { preserveTrace: true, silent: true });
}
