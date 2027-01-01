import type { DecisionTimelineEvent, TurnTrace } from "../chatThreadTypes";

function isDecisionTimelineEvent(value: unknown): value is DecisionTimelineEvent {
  if (!value || typeof value !== "object") {
    return false;
  }
  const event = value as Partial<DecisionTimelineEvent>;
  return Boolean(event.phase && event.title && event.status);
}

export function decisionTimelineFromTrace(trace: TurnTrace): DecisionTimelineEvent[] {
  const rawTimeline = trace.contextSnapshot?.decision_timeline;
  if (!Array.isArray(rawTimeline)) {
    return [];
  }
  const steps = rawTimeline.filter(isDecisionTimelineEvent);
  return steps.every((step) => typeof step.index === "number")
    ? steps.sort((a, b) => Number(a.index) - Number(b.index))
    : steps;
}
