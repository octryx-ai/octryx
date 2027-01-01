import { createContext } from "react";
import type { ThreadSummary } from "../../chatThreadTypes";
import { workspaceHref } from "../../features/extensions/workspaceHomeContext";
import type { Locale } from "../../i18n/index";
import { getThreadSignalKind } from "../threadSignalKind";
import { threadStatusKind } from "../threadStatus";
import { threadStatusLabel } from "../threadStatusText";

export type ReadConversations = (workspaceId: string) => readonly ThreadSummary[];

// null until the thread list is loaded, so "none" is never claimed too early.
export const WorkspaceConversations = createContext<ReadConversations | null>(null);

const ACTIVE_LIMIT = 3;
const RECENT_LIMIT = 5;

export const lastActivityOf = (row: ThreadSummary) => row.lastActivityAt || row.startedAt || "";

/** Conversations that wait for the person, those still running and the newest others; no row is in two groups. */
export function groupConversations(rows: readonly ThreadSummary[]) {
  const sorted = [...rows].sort((a, b) => lastActivityOf(b).localeCompare(lastActivityOf(a)));
  const ofKind = (kind: string) => sorted.filter((row) => getThreadSignalKind(row) === kind).slice(0, ACTIVE_LIMIT);
  const attention = ofKind("attention");
  const running = ofKind("running");
  const recent = sorted.filter((row) => !attention.includes(row) && !running.includes(row)).slice(0, RECENT_LIMIT);
  return { attention, running, recent };
}

export function quickConversations(rows: readonly ThreadSummary[]): ThreadSummary[] {
  const { attention, running, recent } = groupConversations(rows);
  return attention.concat(running, recent).slice(0, RECENT_LIMIT);
}

export function conversationHref(workspaceId: string, sessionId: string): string {
  return workspaceHref(workspaceId, { area: "chat", session_id: sessionId });
}

/** The sidebar's word for the status; "" for idle, done and stopped conversations, which need no look. */
export function conversationState(row: ThreadSummary, locale: Locale): string {
  const kind = threadStatusKind(row);
  return kind === "idle" || kind === "done" || kind === "stopped" ? "" : threadStatusLabel(kind, locale);
}
