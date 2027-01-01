// What a chat is doing right now, read from the statuses the server reports (same order of precedence as the web's
// sidebar). A status this app does not know is said to be unknown, never shown as done.

import { text, type Locale } from "../i18n/index";
import type { DeviceThread } from "./mobileDeviceChats";
import { homeRows, type Activity } from "./mobileTerminalSessions";

export type ChatStatus =
  | "running" | "helpers" | "approval" | "answer" | "failed" | "interrupted" | "checked" | "stopped" | "done"
  | "archived" | "ready" | "offline" | "unknown";
export type ChatStatusTone = "info" | "need" | "problem" | "quiet";
export type ChatFilter = "all" | "needs" | "running" | "problem";

export const CHAT_FILTERS: ChatFilter[] = ["all", "needs", "running", "problem"];

type StatusFields = Pick<DeviceThread, "status" | "runStatus" | "runCompletionReason" | "stopReason" | "latestTurnStopped">;

const RUN_STATUS = new Map<string, ChatStatus>([
  ["in_progress", "running"],
  ["running", "running"],
  ["awaiting_subagents", "helpers"],
  ["waiting_children", "helpers"],
  ["awaiting_approval", "approval"],
  ["failed", "failed"],
  ["stopped", "stopped"],
  ["cancelled", "stopped"],
  ["completed", "done"],
]);
const THREAD_STATUS = new Map<string, ChatStatus>([
  ["running", "running"],
  ["error", "failed"],
  ["failed", "failed"],
  ["pending_approval", "approval"],
]);
const ENDED_STATUS = new Map<string, ChatStatus>([
  ["stopped", "stopped"],
  ["cancelled", "stopped"],
  ["completed", "done"],
  ["archived", "archived"],
]);
const OPEN_STATUS = new Set(["", "active", "idle"]);

const clean = (value: unknown) => String(value ?? "").trim().toLowerCase();

export function threadStatus(thread: StatusFields): ChatStatus {
  const runStatus = clean(thread.runStatus);
  const reason = clean(thread.runCompletionReason);
  const status = clean(thread.status);
  const run = RUN_STATUS.get(runStatus);
  if (run === "running" || run === "helpers" || run === "approval") return run;
  if (reason === "human_input_required") return "answer";
  if (run === "failed") return reason === "interrupted_by_restart" ? "interrupted" : "failed";
  // A chat whose newest turn was stopped by a check is never shown as done.
  if (thread.latestTurnStopped === true) return "checked";
  if (run) return run;
  const current = THREAD_STATUS.get(status);
  if (current) return current;
  if (thread.stopReason === "user_cancelled") return "stopped";
  const ended = ENDED_STATUS.get(status);
  if (ended) return ended;
  return !runStatus && OPEN_STATUS.has(status) ? "ready" : "unknown";
}

export function sessionStatus(activity: Activity): ChatStatus {
  if (activity === "approval") return "approval";
  return activity === "waiting" ? "answer" : "running";
}

const LABELS: Record<ChatStatus, [english: string, german: string]> = {
  running: ["Running", "Läuft"],
  helpers: ["Waiting for helper agents", "Wartet auf Hilfsagenten"],
  approval: ["Needs your approval", "Braucht deine Freigabe"],
  answer: ["Waiting for you", "Wartet auf dich"],
  failed: ["Failed", "Fehlgeschlagen"],
  interrupted: ["Interrupted by restart", "Durch Neustart unterbrochen"],
  checked: ["Stopped by a check", "Von einer Prüfung gestoppt"],
  stopped: ["Stopped", "Gestoppt"],
  done: ["Done", "Fertig"],
  archived: ["Archived", "Archiviert"],
  ready: ["Ready", "Bereit"],
  offline: ["Offline", "Offline"],
  unknown: ["Status unknown", "Status unbekannt"],
};

export const chatStatusText = (locale: Locale, status: ChatStatus): string => text(locale, ...LABELS[status]);

export function chatStatusTone(status: ChatStatus): ChatStatusTone {
  if (status === "running" || status === "helpers") return "info";
  if (status === "approval" || status === "answer") return "need";
  if (status === "failed" || status === "interrupted" || status === "checked") return "problem";
  return "quiet";
}

const FILTER_TONE: Record<Exclude<ChatFilter, "all">, ChatStatusTone> = { needs: "need", running: "info", problem: "problem" };

export function inChatFilter(status: ChatStatus, filter: ChatFilter): boolean {
  return filter === "all" || chatStatusTone(status) === FILTER_TONE[filter];
}

export function chatFilterCounts(statuses: ChatStatus[]): Record<ChatFilter, number> {
  const count = (filter: ChatFilter) => statuses.filter((status) => inChatFilter(status, filter)).length;
  return { all: count("all"), needs: count("needs"), running: count("running"), problem: count("problem") };
}

/** The chat to go on with: the newest one the phone can write to (a terminal session is answered in its terminal). */
export function resumableThread(threads: DeviceThread[]): DeviceThread | null {
  for (const row of homeRows([], threads))
    if (row.kind === "thread" && threadStatus(row.thread) !== "archived") return row.thread;
  return null;
}
