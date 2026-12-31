import type { ThreadSummary } from "../chatThreadTypes";
import type { Locale } from "../i18n/index";
import { threadStatusLabel, threadStopText } from "./threadStatusText";

export function getThreadSignalKind(thread: ThreadSummary) {
  const runStatus = String(thread.runStatus || "")
    .trim()
    .toLowerCase();
  const runReason = String(thread.runCompletionReason || "")
    .trim()
    .toLowerCase();
  if (runStatus === "in_progress") {
    return "running";
  }
  if (runStatus === "awaiting_approval") {
    return "attention";
  }
  if (runReason === "human_input_required") {
    return "attention";
  }
  if (runStatus === "failed") {
    return "error";
  }
  // A thread whose newest turn was stopped by a check is never shown as done.
  if (thread.latestTurnStopped === true) {
    return "turn-stopped";
  }
  if (runStatus === "stopped") {
    return "stopped";
  }
  if (runStatus === "completed") {
    return "done";
  }
  if (thread.status === "running") {
    return "running";
  }
  if (thread.status === "error") {
    return "error";
  }
  if (thread.status === "pending_approval") {
    return "attention";
  }
  if (thread.stopReason === "user_cancelled") {
    return "stopped";
  }
  if (thread.status === "archived") {
    return "stopped";
  }
  return "done";
}

/** The label of a status that needs a look, with its stop cause; null for a quiet one. */
export function threadSignalLabel(kind: string, stopReason?: unknown, locale: Locale = "en"): string | null {
  switch (kind) {
    case "turn-stopped":
      return threadStopText(stopReason, locale);
    case "approval":
    case "attention":
    case "running":
    case "error":
      return threadStatusLabel(kind, locale);
    default:
      return null;
  }
}
