import type { TurnTrace } from "../chatThreadTypes";
import type { ListSpec } from "../foundry/contracts";
import { StandardList } from "../foundry/StandardList";
import { StatusLabel } from "../layout/StatusLabel";
import { toolStatusLabel } from "./toolStatusLabel";
import { modelAttempts, stepTone, type ModelAttempt, type TraceIssue, type TraceOutcomeView } from "./traceOutcomeModel";

const MAX_ISSUES = 5;

function StepStatus({ status }: { status: string }) {
  return <StatusLabel label={toolStatusLabel(status)} tone={stepTone(status)} />;
}

function IssueRow({ issue }: { issue: TraceIssue }) {
  return (
    <li className="trace-outcome__issue">
      <div className="trace-outcome__line">
        <strong>{issue.title}</strong>
        <StepStatus status={issue.status} />
        {issue.duration ? <span className="trace-outcome__muted">{issue.duration}</span> : null}
      </div>
      {issue.detail ? <p className="trace-outcome__detail">{issue.detail}</p> : null}
    </li>
  );
}

export function TraceOutcome({ outcome }: { outcome: TraceOutcomeView | null }) {
  if (!outcome) return null;
  const hidden = Math.max(0, outcome.issues.length - MAX_ISSUES);
  return (
    <section className="trace-outcome" aria-label="Outcome">
      <div className="trace-outcome__line">
        <h4 className="trace-outcome__title">Outcome</h4>
        {outcome.label ? <StatusLabel label={outcome.label} tone={outcome.tone} /> : null}
      </div>
      {outcome.reason ? <p className="trace-outcome__detail">{outcome.reason}</p> : null}
      {outcome.nextAction ? <p className="trace-outcome__detail">{`Next: ${outcome.nextAction}`}</p> : null}
      {outcome.issues.length ? (
        <ul className="trace-outcome__issues" aria-label="Problems">
          {outcome.issues.slice(-MAX_ISSUES).map((issue) => <IssueRow key={issue.id} issue={issue} />)}
        </ul>
      ) : null}
      {hidden ? (
        <p className="trace-outcome__muted">
          {`${hidden} earlier problem${hidden === 1 ? " is" : "s are"} in the steps below.`}
        </p>
      ) : null}
    </section>
  );
}

const ATTEMPTS: ListSpec<ModelAttempt> = {
  title: "Model attempts",
  empty: "No model attempts were recorded.",
  keyOf: (attempt) => attempt.id,
  columns: [
    { id: "model", label: "Model", cell: (attempt) => attempt.title },
    { id: "status", label: "Status", cell: (attempt) => <StepStatus status={attempt.status} /> },
    { id: "duration", label: "Duration", align: "right", cell: (attempt) => attempt.duration ?? "—" },
  ],
};

export function TraceModelAttempts({ trace }: { trace: TurnTrace }) {
  const attempts = modelAttempts(trace);
  return attempts.length ? <StandardList spec={ATTEMPTS} rows={attempts} /> : null;
}
