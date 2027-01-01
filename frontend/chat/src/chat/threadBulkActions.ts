import {
  bulkRequestBody,
  type ThreadBulkAction,
  type ThreadSelection,
} from "./threadSelection";
import type { Locale } from "../i18n/index";
import { openChatId } from "./sendOwnership";
import type { ThreadBulkResult, ThreadBulkSkipReason } from "./threadBulkResult";
import { bulkResultText } from "./threadBulkText";
import { refreshChangedThreads, type RefreshThreadListFn } from "./threadChangeRefresh";

export type { ThreadBulkResult, ThreadBulkSkipReason } from "./threadBulkResult";

type ReadJsonFn = <T>(input: string, init?: RequestInit) => Promise<T>;

type LoadStateFn = (
  search?: string,
  options?: { preserveTrace?: boolean; silent?: boolean },
) => Promise<void>;

type ThreadBulkPayload = {
  affected_ids?: string[];
  skipped?: Array<{ id: string; reason: ThreadBulkSkipReason }>;
  counts?: { running?: number; sub_chats?: number };
  by_project?: Array<{ project_id: string; project_name: string; count: number }>;
};

export const THREAD_BULK_URL = "/chat/api/threads/bulk";

function toResult(payload: ThreadBulkPayload): ThreadBulkResult {
  return {
    affectedIds: payload.affected_ids ?? [],
    skipped: payload.skipped ?? [],
    running: payload.counts?.running ?? 0,
    subChats: payload.counts?.sub_chats ?? 0,
    byProject: (payload.by_project ?? []).map((row) => ({
      projectId: row.project_id,
      projectName: row.project_name,
      count: row.count,
    })),
  };
}

async function postBulk(readJson: ReadJsonFn, body: unknown): Promise<ThreadBulkResult> {
  return toResult(
    await readJson<ThreadBulkPayload>(THREAD_BULK_URL, {
      method: "POST",
      body: JSON.stringify(body),
    }),
  );
}

export function previewThreadBulkAction(
  readJson: ReadJsonFn,
  selection: ThreadSelection,
  action: ThreadBulkAction,
): Promise<ThreadBulkResult> {
  return postBulk(readJson, bulkRequestBody(selection, action, true));
}

export async function performThreadBulkAction({
  readJson,
  loadState,
  refreshThreadList,
  selection,
  action,
  selectedSessionId,
  newThreadSearch,
  forgetThreads,
}: {
  readJson: ReadJsonFn;
  loadState: LoadStateFn;
  refreshThreadList?: RefreshThreadListFn;
  selection: ThreadSelection;
  action: ThreadBulkAction;
  selectedSessionId: string | null;
  newThreadSearch: string;
  forgetThreads?: (ids: string[]) => void;
}): Promise<ThreadBulkResult> {
  let result: ThreadBulkResult | null = null;
  try {
    result = await postBulk(readJson, bulkRequestBody(selection, action));
    if (action !== "restore") {
      forgetThreads?.(result.affectedIds);
    }
    return result;
  } finally {
    // The chat open now, not the one open at the click: the user may have switched meanwhile.
    const openId = openChatId(selectedSessionId);
    const changedIds = result?.affectedIds ?? [];
    if (action !== "restore" && openId && changedIds.includes(openId)) {
      window.history.replaceState({}, "", `/chat${newThreadSearch}`);
      await loadState(newThreadSearch);
    } else {
      await refreshChangedThreads({ loadState, refreshThreadList, shownId: selectedSessionId, changedIds });
    }
  }
}

export async function restoreThreads({
  readJson,
  loadState,
  refreshThreadList,
  selectedSessionId,
  ids,
}: {
  readJson: ReadJsonFn;
  loadState: LoadStateFn;
  refreshThreadList?: RefreshThreadListFn;
  selectedSessionId: string | null;
  ids: string[];
}): Promise<ThreadBulkResult> {
  let result: ThreadBulkResult | null = null;
  try {
    result = await postBulk(readJson, { action: "restore", ids, scopes: [] });
    return result;
  } finally {
    await refreshChangedThreads({
      loadState, refreshThreadList, shownId: selectedSessionId, changedIds: result?.affectedIds ?? [],
    });
  }
}

export async function fetchThreadGroupCount(
  readJson: ReadJsonFn,
  projectId: string,
  query: string,
): Promise<{ count: number; asOf: string }> {
  const params = new URLSearchParams({ project_id: projectId, q: query });
  const payload = await readJson<{ count?: number; asOf?: string }>(
    `/chat/api/thread-groups/count?${params.toString()}`,
  );
  return { count: payload.count ?? 0, asOf: payload.asOf ?? "" };
}

export function bulkResultMessage(action: ThreadBulkAction, result: ThreadBulkResult, locale: Locale = "en"): string {
  return bulkResultText(action, result, locale);
}
