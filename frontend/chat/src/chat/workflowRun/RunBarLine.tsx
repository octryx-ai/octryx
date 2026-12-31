import { useLocale } from "../../i18n/index";
import { StatusLabel } from "../../layout/StatusLabel";
import { workSummary } from "../../features/workflowRun/teamworkModel";
import { FOLLOW_UP_NOT_STARTED, followUpFailure, SAMPLE_RUN_LABEL, SAMPLE_RUN_TEXT, sampleRunBadge } from "../../features/workflowRun/workflowRunModel";
import { TEST_ALERT_TEXT } from "../../features/workflowRun/workflowRunPayloadView";
import { runStatusLabel } from "../../features/workflowRun/workflowRunStatus";
import { type RunAction, type WorkflowRun } from "../../features/workflowRun/workflowRunTypes";
import { runActsAtOnce, runPhaseShort, runPlaceText, runWorkflowName } from "./runBarModel";
import { runNextAction, runStateTone } from "./runCardModel";

function runSummaryText(run: WorkflowRun): string {
  // On a Parallel work box the line says how the split stands ("4 items · 2 running").
  const split = run.current_node?.kind === "parallel_work" && run.status !== "completed" ? workSummary(run.work) : "";
  return [runWorkflowName(run), runPhaseShort(run), split].filter(Boolean).join(" · ");
}

function RunBarLabels({ run }: { run: WorkflowRun }) {
  const locale = useLocale();
  return (
    <>
      <StatusLabel label={runStatusLabel(run, locale)} tone={runStateTone(run)} testId="workflow-run-bar-state" />
      {run.test_alert ? <StatusLabel label="Test alert" tone="attention" title={TEST_ALERT_TEXT} /> : null}
      {followUpFailure(run) ? (
        <StatusLabel label={FOLLOW_UP_NOT_STARTED} tone="attention" title={followUpFailure(run)?.text}
          testId="workflow-run-follow-up-label" />
      ) : null}
      {sampleRunBadge(run) ? (
        <StatusLabel label={SAMPLE_RUN_LABEL} tone="info" title={SAMPLE_RUN_TEXT} testId="workflow-run-sample" />
      ) : null}
    </>
  );
}

// The run bar's one line: "Workflow · Phase n/m", the state, where it runs and the next action at its end.
export function RunBarLine({ run, open, deciding, detailsId, busy, setOpen, onChoose }: {
  run: WorkflowRun;
  open: boolean;
  deciding: boolean;
  detailsId: string;
  busy: boolean;
  setOpen: (next: boolean) => void;
  onChoose: (action: RunAction) => void;
}) {
  const nextAction = runNextAction(run);
  const summary = runSummaryText(run);
  const place = runPlaceText(run.runtime_target);
  return (
    <div className="run-bar__line">
      <button
        type="button"
        className="run-bar__toggle"
        aria-expanded={open}
        aria-controls={detailsId}
        title={open ? "Hide run details" : "Show run details"}
        data-testid="workflow-run-bar-toggle"
        onClick={() => setOpen(!open)}
      >
        <span className="run-bar__chevron" aria-hidden="true">{open ? "▾" : "▸"}</span>
        <span className="run-bar__summary" title={summary}>{summary}</span>
      </button>
      <RunBarLabels run={run} />
      {place ? <span className="run-bar__place" title={place} data-testid="workflow-run-bar-place">{place}</span> : null}
      {nextAction && !(deciding && open) ? (
        <button
          type="button"
          className="work-area__button work-area__button--primary run-bar__next"
          data-testid="workflow-run-next-action"
          disabled={busy}
          onClick={() => (runActsAtOnce(nextAction) && !deciding ? onChoose(nextAction) : setOpen(true))}
        >
          {nextAction.label}
        </button>
      ) : null}
    </div>
  );
}
