// The status of a chat row, its filter group, and the status filter over the loaded chats. Pure.
import type { ThreadGroup, ThreadSummary } from "../chatThreadTypes";
import type { Locale } from "../i18n/index";
import { getThreadSignalKind } from "./threadSignalKind";
import {
  threadStatusLabel,
  type ThreadStatusFilterValue,
  type ThreadStatusGroup,
  type ThreadStatusKind,
} from "./threadStatusText";

/** Every status a row can show, most urgent first; also the legend. */
export const THREAD_STATUS_KINDS: readonly ThreadStatusKind[] = [
  "approval", "attention", "running", "helpers", "error", "turn-stopped", "stopped", "done", "idle",
];

export const THREAD_STATUS_FILTERS: readonly ThreadStatusFilterValue[] = [
  "all", "approval", "attention", "running", "problem", "idle",
];

const GROUP_OF: Record<ThreadStatusKind, ThreadStatusGroup> = {
  approval: "approval",
  attention: "attention",
  helpers: "running",
  running: "running",
  error: "problem",
  "turn-stopped": "problem",
  stopped: "idle",
  done: "idle",
  idle: "idle",
};

/** A group as the list shows it; `statusFilter` is set while a status filter leaves chats out. */
export type ListedThreadGroup = ThreadGroup & {
  statusFilter?: { value: ThreadStatusGroup; source: ThreadGroup };
};

const word = (value: string | null | undefined) => String(value ?? "").trim().toLowerCase();

/** Refines the signal: approval apart from an open question, and "done" only when something reported it. */
export function threadStatusKind(thread: ThreadSummary): ThreadStatusKind {
  const signal = getThreadSignalKind(thread);
  const runStatus = word(thread.runStatus);
  if (signal === "attention") {
    const asksForAnswer = runStatus !== "awaiting_approval"
      && word(thread.runCompletionReason) === "human_input_required";
    return asksForAnswer ? "attention" : "approval";
  }
  if (signal !== "done" || runStatus === "completed") {
    return signal;
  }
  if (["awaiting_subagents", "waiting_children"].includes(runStatus || word(thread.status))) return "helpers";
  switch (word(thread.status)) {
    case "completed":
      return "done";
    case "failed":
      return "error";
    case "stopped":
    case "cancelled":
      return "stopped";
    default:
      return "idle";
  }
}

/** The groups a chat belongs to, sub-chats included, so a folded sub-chat that waits is still found. */
export function threadStatusGroups(thread: ThreadSummary): ThreadStatusGroup[] {
  const found: ThreadStatusGroup[] = [];
  const visit = (current: ThreadSummary) => {
    const group = GROUP_OF[threadStatusKind(current)];
    if (group !== "idle" && !found.includes(group)) {
      found.push(group);
    }
    (current.subThreads ?? []).forEach(visit);
  };
  visit(thread);
  return found.length ? found : ["idle"];
}

export function threadMatchesStatus(thread: ThreadSummary, filter: ThreadStatusFilterValue): boolean {
  return filter === "all" || threadStatusGroups(thread).includes(filter);
}

/** Loaded top-level chats per filter; a chat with a waiting sub-chat can count in two groups. */
export function countThreadStatuses(groups: ThreadGroup[]): Record<ThreadStatusFilterValue, number> {
  const counts = { all: 0, approval: 0, attention: 0, running: 0, problem: 0, idle: 0 };
  groups.forEach((group) => group.sessions.forEach((thread) => {
    counts.all += 1;
    threadStatusGroups(thread).forEach((status) => { counts[status] += 1; });
  }));
  return counts;
}

/** Keeps a group without a match while it has unloaded chats: its "Load more" may still find one. */
export function filterGroupsByStatus(groups: ThreadGroup[], filter: ThreadStatusFilterValue): ListedThreadGroup[] {
  if (filter === "all") {
    return groups;
  }
  return groups
    .map((source) => {
      const sessions = source.sessions.filter((thread) => threadMatchesStatus(thread, filter));
      return { ...source, sessions, totalThreadCount: sessions.length, statusFilter: { value: filter, source } };
    })
    .filter((group) => group.sessions.length > 0 || group.hasMore);
}

export const groupTotal = (group: ThreadGroup) => group.totalThreadCount ?? group.sessions.length;

/** What folded sub-chats need or do now ("Needs approval (1)"); empty when all of them are quiet. */
export function nestedStatusText(threads: ThreadSummary[], locale: Locale): string {
  const kinds: ThreadStatusKind[] = [];
  const visit = (thread: ThreadSummary) => {
    kinds.push(threadStatusKind(thread));
    (thread.subThreads ?? []).forEach(visit);
  };
  threads.forEach(visit);
  return THREAD_STATUS_KINDS
    .filter((kind) => GROUP_OF[kind] !== "idle" && kinds.includes(kind))
    .map((kind) => `${threadStatusLabel(kind, locale)} (${kinds.filter((other) => other === kind).length})`)
    .join(" · ");
}
