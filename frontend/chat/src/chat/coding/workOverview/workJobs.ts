// One job per Work item id, with every recorded agent run, why it waits for a person and where to go next.
import { PLAN_STATUS } from "../../work/planStatus";
import { arrayValue } from "../codingDetailValues";
import { ATTENTION_SESSION_STATES } from "../codingQueuePresenter";
import { codingNextAction, sessionEnded } from "../codingSessionSteps";
import { latestAgentSessions, recordValue } from "../codingSessionValues";
import type { CodingAgentChatSession, CodingSessionSummary } from "../codingTypes";
import { exactPlanHref, listEntries, workItemHref } from "../codingWorkActionModel";

export type WaitingReason =
  | "run_decision"
  | "blocked"
  | "needs_replan"
  | "needs_human_review"
  | "changes_requested"
  | "plan_review"
  | "plan_questions"
  | "plan_draft"
  | "plan_replace"
  | "run_failed"
  | "review"
  | "ready_to_start";

export type JobLink = { label: string; href: string; external: boolean };

export type WorkJob = {
  id: string;
  session: CodingSessionSummary;
  // Newest first; a restarted or repeated run stays in the list.
  runs: CodingAgentChatSession[];
  waiting: { reason: WaitingReason; recorded: string | null } | null;
  // Null: the next step is inside the session itself.
  link: JobLink | null;
};

const DECISION_RUNS: ReadonlySet<string> = new Set(["awaiting_approval", "needs_approval", "needs_configuration", "needs_clarification"]);
const FAILED_RUNS: ReadonlySet<string> = new Set(["failed", "error"]);
const PLAN_REASONS = new Map<string, WaitingReason>([
  [PLAN_STATUS.readyForReview, "plan_review"],
  [PLAN_STATUS.needsClarification, "plan_questions"],
  [PLAN_STATUS.draft, "plan_draft"],
  [PLAN_STATUS.rejected, "plan_replace"],
  [PLAN_STATUS.superseded, "plan_replace"],
]);
const PLAN_LINKS: ReadonlySet<WaitingReason> = new Set<WaitingReason>([
  "needs_replan", "plan_review", "plan_questions", "plan_draft", "plan_replace",
]);
const ITEM_LINKS: ReadonlySet<WaitingReason> = new Set<WaitingReason>(["blocked", "needs_human_review"]);

export function runStatus(run: CodingAgentChatSession): string {
  return String(run.run_status || run.status || "").trim().toLowerCase();
}

function waitingReason(session: CodingSessionSummary, latest: CodingAgentChatSession | null): WaitingReason | null {
  if (sessionEnded(session)) return null;
  const status = latest ? runStatus(latest) : "";
  if (DECISION_RUNS.has(status)) return "run_decision";
  if (ATTENTION_SESSION_STATES.has(session.state)) return session.state as WaitingReason;
  const plan = PLAN_REASONS.get(session.latestPlanStatus || "");
  if (plan) return plan;
  if (FAILED_RUNS.has(status)) return "run_failed";
  if (session.state === "pr_open" || session.state === "review_ready") return "review";
  return session.state === "approved" && !latest ? "ready_to_start" : null;
}

// The service's own words for the reason, when the list carries any.
function recordedReason(session: CodingSessionSummary, reason: WaitingReason): string | null {
  if (reason === "changes_requested") {
    return session.review.status === "block" ? session.review.reason.trim() || null : null;
  }
  if (!ITEM_LINKS.has(reason)) return null;
  const fields = recordValue(session.workItem.source_fields);
  const entries = [
    ...arrayValue(fields?.blockers),
    ...arrayValue(fields?.open_questions),
    ...(session.workItem.automation_eligibility?.blocking_reasons || []),
  ];
  return listEntries(entries).shown[0] ?? null;
}

function jobLink(session: CodingSessionSummary, reason: WaitingReason | null, latest: CodingAgentChatSession | null): JobLink | null {
  if (reason && PLAN_LINKS.has(reason)) {
    const planId = session.review.status === "unavailable" ? null : session.review.planId;
    return planId
      ? { label: "Open plan", href: exactPlanHref(session.id, planId), external: false }
      : { label: "Open Work item", href: workItemHref(session.id), external: false };
  }
  if (reason && ITEM_LINKS.has(reason)) return { label: "Open Work item", href: workItemHref(session.id), external: false };
  if (reason === "run_decision" || reason === "run_failed") {
    return latest?.chat_url ? { label: "Open task chat", href: latest.chat_url, external: false } : null;
  }
  const next = codingNextAction(session, false);
  return next?.kind === "link" && next.href ? { label: next.label, href: next.href, external: Boolean(next.external) } : null;
}

function toJob(related: CodingSessionSummary[]): WorkJob {
  const session = related[0];
  const known = new Map<string, CodingAgentChatSession>();
  related.forEach((entry) => entry.agentSessions.forEach((run) => {
    if (!known.has(run.id)) known.set(run.id, run);
  }));
  const runs = latestAgentSessions(Array.from(known.values()));
  const latest = runs[0] || null;
  const reason = waitingReason(session, latest);
  return {
    id: session.id,
    session,
    runs,
    waiting: reason ? { reason, recorded: recordedReason(session, reason) } : null,
    link: jobLink(session, reason, latest),
  };
}

/** Grouped by Work item id only, never by title or key; jobs that wait for a person lead, the given order stays otherwise. */
export function workJobs(sessions: CodingSessionSummary[]): WorkJob[] {
  const groups = new Map<string, CodingSessionSummary[]>();
  sessions.forEach((session) => groups.set(session.id, [...(groups.get(session.id) || []), session]));
  return Array.from(groups.values())
    .map(toJob)
    .sort((left, right) => Number(!left.waiting) - Number(!right.waiting));
}
