// Status labels for a chat session: run status, resume notice and thread lifecycle.
import type { SelectedSession } from "../chatThreadTypes";

function runningLabel(session: SelectedSession) {
  const resumeState = String(session.resumeState || "")
    .trim()
    .toLowerCase();
  if (resumeState === "approval_approved") {
    return "Resuming after approval";
  }
  if (resumeState === "approval_rejected") {
    return "Resuming after rejection";
  }
  return "Running";
}

export function getSessionStatusLabel(
  session: SelectedSession | null,
  isRunning: boolean,
) {
  const runStatus = String(session?.runStatus || "")
    .trim()
    .toLowerCase();
  const runReason = String(session?.runCompletionReason || "")
    .trim()
    .toLowerCase();
  if (!session) {
    return "Ready";
  }
  if (
    isRunning ||
    runStatus === "in_progress" ||
    session.status === "running"
  ) {
    return runningLabel(session);
  }
  if (
    runStatus === "awaiting_approval" ||
    session.status === "pending_approval"
  ) {
    return "Approval needed";
  }
  if (runReason === "human_input_required") {
    return "Needs input";
  }
  if (runStatus === "failed" && runReason === "interrupted_by_restart") {
    return "Interrupted by restart";
  }
  if (runStatus === "failed") {
    return "Failed";
  }
  if (runStatus === "stopped" || session.stopReason === "user_cancelled") {
    return "Stopped";
  }
  if (runStatus === "completed") {
    if (runReason === "no_changes_needed") {
      return "Done (no changes)";
    }
    return "Done";
  }
  return "Ready";
}

export function shouldShowResumeNotice(
  session: SelectedSession | null,
  isRunning: boolean,
) {
  const resumeState = String(session?.resumeState || "")
    .trim()
    .toLowerCase();
  if (!resumeState) {
    return false;
  }
  return Boolean(
    isRunning ||
    String(session?.runStatus || "")
      .trim()
      .toLowerCase() === "in_progress" ||
    String(session?.status || "")
      .trim()
      .toLowerCase() === "running",
  );
}

export function getThreadLifecycleLabel(session: SelectedSession | null) {
  const status = String(session?.status || "")
    .trim()
    .toLowerCase();
  if (!session) {
    return "Ready";
  }
  if (status === "running") {
    return "Running";
  }
  if (status === "pending_approval") {
    return "Approval needed";
  }
  if (status === "archived") {
    return "Archived";
  }
  if (status === "error") {
    return "Error";
  }
  if (status === "failed") {
    return "Failed";
  }
  if (status === "stopped" || session.stopReason === "user_cancelled") {
    return "Stopped";
  }
  if (status === "completed") {
    return "Completed";
  }
  if (status === "cancelled") {
    return "Cancelled";
  }
  if (status === "unconfirmed") {
    return "Ended (outcome unconfirmed)";
  }
  return "Active";
}
