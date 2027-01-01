import { toolStatusLabel } from "./toolStatusLabel";
import type { TurnTrace } from "../chatThreadTypes";
import { decisionTimelineFromTrace } from "./traceDecisionTimelineModel";
import { stepTone } from "./traceOutcomeModel";
import { TraceValue } from "./traceUiComponents";

function statusClassName(status: string) {
  const normalized = String(status || "info")
    .trim()
    .toLowerCase();
  if (["ok", "success", "completed"].includes(normalized)) {
    return "turn-decision-timeline__status turn-decision-timeline__status--ok";
  }
  if (stepTone(normalized) === "problem") {
    return "turn-decision-timeline__status turn-decision-timeline__status--error";
  }
  if (["pending", "waiting"].includes(normalized) || stepTone(normalized) === "attention") {
    return "turn-decision-timeline__status turn-decision-timeline__status--pending";
  }
  return "turn-decision-timeline__status";
}

export function TraceDecisionTimeline({ trace }: { trace: TurnTrace }) {
  const timeline = decisionTimelineFromTrace(trace);
  if (!timeline.length) {
    return null;
  }
  return (
    <section className="turn-trace-section turn-decision-timeline">
      <h4>Decision Timeline</h4>
      <ol className="turn-decision-timeline__list">
        {timeline.map((event, fallbackIndex) => (
          <li
            key={`${event.index ?? fallbackIndex}-${event.phase}-${event.title}`}
            className="turn-decision-timeline__item"
          >
            <div className="turn-decision-timeline__marker">
              {event.index ?? fallbackIndex + 1}
            </div>
            <div className="turn-decision-timeline__body">
              <div className="turn-decision-timeline__head">
                <span className="turn-decision-timeline__phase">
                  {event.phase}
                </span>
                <span className={statusClassName(event.status)}>
                  {toolStatusLabel(event.status)}
                </span>
              </div>
              <div className="turn-decision-timeline__title">
                {event.title}
              </div>
              {event.detail ? (
                <div className="turn-decision-timeline__detail">
                  {event.detail}
                </div>
              ) : null}
              {event.metadata ? (
                <details className="turn-decision-timeline__metadata">
                  <summary>Metadata</summary>
                  <TraceValue value={event.metadata} />
                </details>
              ) : null}
            </div>
          </li>
        ))}
      </ol>
    </section>
  );
}

