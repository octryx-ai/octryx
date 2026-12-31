// Outcome and problems of a trace, read only from recorded statuses; a missing status is never read as success.
import type { ToolEvent, TurnTrace } from "../chatThreadTypes";
import { parseChatTimestamp } from "../features/format/chatTimestamp";
import { statusTone, type StatusTone } from "../layout/StatusLabel";
import { presentNextAction, presentTurnExecutionState, type TurnExecutionTone } from "./run/turnExecutionSummaryPresentation";
import type { TurnExecutionSummaryLoad } from "./run/turnExecutionSummary.types";
import { decisionTimelineFromTrace } from "./traceDecisionTimelineModel";
import { formatDurationMs, humanizeToolName, visibleToolEvents } from "./traceToolEventValues";
import { summarizeToolEvent } from "./traceUiHelpers";

export type TraceIssue = { id: string; title: string; status: string; duration: string | null; detail: string };
export type TraceOutcomeView = {
  label: string | null;
  tone: StatusTone;
  reason: string | null;
  nextAction: string | null;
  issues: TraceIssue[];
};
export type ModelAttempt = { id: string; title: string; status: string; duration: string | null; error: string };

const MAX_DETAIL = 240;
const SUMMARY_TONES: Record<TurnExecutionTone, StatusTone> = {
  neutral: "neutral", attention: "attention", blocked: "problem", error: "problem",
};

export function stepTone(status: unknown): StatusTone {
  const key = String(status ?? "").trim().toLowerCase();
  if (/^(timeout|timed_out)$/.test(key)) return "problem";
  if (/^(awaiting|waiting|pending)_approval$/.test(key)) return "attention";
  if (key === "pending" || key === "waiting") return "info";
  return statusTone(key);
}

function clip(value: unknown): string {
  const line = typeof value === "string" ? value.trim() : "";
  return line.length > MAX_DETAIL ? `${line.slice(0, MAX_DETAIL)}…` : line;
}

function toolIssueDetail(event: ToolEvent): string {
  const { result } = event;
  if (typeof result === "string") return clip(result.trim().split("\n")[0]);
  const error = result && typeof result === "object" && !Array.isArray(result) ? result.error : null;
  return clip(error) || clip(summarizeToolEvent(event));
}

export function chronologicalToolEvents(events: ToolEvent[]): ToolEvent[] {
  const timed = events.map((event) => ({ event, time: parseChatTimestamp(event.createdAt)?.getTime() }));
  if (timed.some(({ time }) => time === undefined)) return events;
  return timed.sort((a, b) => Number(a.time) - Number(b.time)).map(({ event }) => event);
}

const calls = (count: number) => `${count} tool call${count === 1 ? "" : "s"}`;

export function toolEventsOutcome(events: ToolEvent[]): TraceOutcomeView | null {
  const visible = visibleToolEvents(events);
  if (!visible.length) return null;
  const withTone = (tone: StatusTone) => visible.filter((event) => stepTone(event.status) === tone);
  const problems = withTone("problem");
  const waiting = withTone("attention").length;
  const running = withTone("info").length;
  const [label, tone]: [string, StatusTone] = problems.length
    ? [`${problems.length} of ${calls(visible.length)} did not complete`, "problem"]
    : waiting ? [`${calls(waiting)} waiting for approval`, "attention"]
      : running ? [`${calls(running)} in progress`, "info"] : ["No failed tool calls", "neutral"];
  return {
    label, tone, reason: null, nextAction: null,
    issues: problems.map((event) => ({
      id: event.id, title: humanizeToolName(event.toolName), status: event.status,
      duration: formatDurationMs(event.durationMs), detail: toolIssueDetail(event),
    })),
  };
}

export function modelAttempts(trace: TurnTrace): ModelAttempt[] {
  const attempts = trace.rawOutput?.runtime_attempts;
  if (!Array.isArray(attempts)) return [];
  return attempts
    .filter((attempt) => attempt && typeof attempt === "object" && !Array.isArray(attempt))
    .map((attempt: Record<string, unknown>, index) => ({
      id: String(index),
      title: [attempt.provider, attempt.model].map((part) => String(part ?? "").trim()).filter(Boolean).join(" / ")
        || `Attempt ${index + 1}`,
      status: String(attempt.status || "unknown"),
      duration: formatDurationMs(Number(attempt.duration_ms || 0)),
      error: clip(attempt.error),
    }));
}

export function turnOutcome(trace: TurnTrace, load?: TurnExecutionSummaryLoad): TraceOutcomeView | null {
  const summary = load?.status === "ready" ? load.summary : null;
  const issues: TraceIssue[] = [
    ...decisionTimelineFromTrace(trace).filter((step) => stepTone(step.status) === "problem").map((step, index) => ({
      id: `step-${index}`, title: step.title, status: step.status, duration: null, detail: clip(step.detail),
    })),
    ...modelAttempts(trace).filter((attempt) => attempt.error || stepTone(attempt.status) === "problem")
      .map(({ id, title, status, duration, error }) => ({ id: `attempt-${id}`, title, status, duration, detail: error })),
  ];
  if (!summary && !issues.length) return null;
  const state = summary ? presentTurnExecutionState(summary.state) : null;
  return {
    label: state?.label ?? null,
    tone: state ? SUMMARY_TONES[state.tone] : "neutral",
    reason: summary ? summary.stateReason.text ?? state?.description ?? null : null,
    nextAction: summary ? presentNextAction(summary.nextAction) : null,
    issues,
  };
}
