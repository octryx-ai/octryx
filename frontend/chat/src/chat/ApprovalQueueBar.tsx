// The waiting decisions above the composer: it leads to each card and never decides itself.
import { useId, useState } from "react";

import { RedactedText } from "../features/redaction/RedactedText";
import { StatusLabel } from "../layout/StatusLabel";
import type { PendingDecision } from "./approvalQueueModel";
import { useTimelineJump } from "./messageTimelineJump";

export function ApprovalQueueBar({ decisions }: { decisions: readonly PendingDecision[] }) {
  const jump = useTimelineJump();
  const titleId = useId();
  const [visitedId, setVisitedId] = useState<string | null>(null);
  if (!decisions.length) return null;

  const visited = decisions.findIndex((decision) => decision.id === visitedId);
  const next = decisions[(visited + 1) % decisions.length];
  const review = () => {
    if (next.targetId && jump(next.targetId)) setVisitedId(next.id);
  };
  const count = decisions.length;
  return (
    <section className="chat20-decisions" aria-label="Pending decisions" data-testid="pending-decisions">
      <div className="chat20-decisions__row">
        <span role="status">
          <StatusLabel label={`${count} ${count === 1 ? "decision" : "decisions"} waiting`} tone="attention" />
        </span>
        <span id={titleId} className="chat20-decisions__title"><RedactedText value={next.title} /></span>
        {next.targetId ? (
          <button type="button" className="ds-btn ds-btn--sm" aria-describedby={titleId} onClick={review}>
            {count === 1 ? "Review" : "Review next"}
          </button>
        ) : (
          <span className="chat20-decisions__hint">Load older messages to decide</span>
        )}
      </div>
    </section>
  );
}
