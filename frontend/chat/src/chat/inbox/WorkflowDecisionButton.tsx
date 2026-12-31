import { RunPayload } from "../workflowRun/RunPayload";
import { actionReady } from "../../features/workflowRun/workflowRunRequests";
import { payloadView } from "../../features/workflowRun/workflowRunPayloadView";
import { type RunAction, type RunActionValue } from "../../features/workflowRun/workflowRunTypes";
import { useWorkflowDecision } from "./useWorkflowDecision";

export function WorkflowDecisionButton({ runId }: { runId: string }) {
  return <DecisionPanel key={runId} runId={runId} />;
}

function DecisionPanel({ runId }: { runId: string }) {
  const { open, run, busy, problem, show, close, valueOf, choose, change } = useWorkflowDecision(runId);

  return <span>
    <button type="button" className="admin-panel__action-btn" disabled={busy} onClick={() => void show()}>
      {busy ? "Loading…" : "Open decision"}
    </button>
    {open ? <section aria-label="Workflow decision" aria-live="polite">
      <button type="button" className="admin-panel__action-btn" disabled={busy} onClick={close}>Close decision</button>
      {run ? <>
        <h3>{run.title}</h3>
        {run.waiting?.question ? <p>{run.waiting.question}</p> : null}
        <RunPayload view={payloadView(run.waiting ?? null)} />
        {run.waiting?.payload_hash ? <p>Payload hash: <code>{run.waiting.payload_hash}</code></p> : null}
        <div role="group" aria-label="Decision actions">
          {run.actions.filter(action => !action.input || ["text", "number", "runtime_target"].includes(action.input.kind))
            .map(action => <DecisionAction key={action.key} action={action} value={valueOf(action)} busy={busy}
              onChange={value => change(action.key, value)} onChoose={() => void choose(action)} />)}
        </div>
      </> : null}
      {problem ? <p role="status">{problem}</p> : null}
    </section> : null}
  </span>;
}

function DecisionAction({ action, value, busy, onChange, onChoose }: {
  action: RunAction;
  value: RunActionValue;
  busy: boolean;
  onChange: (value: number | string) => void;
  onChoose: () => void;
}) {
  return <span>
    {action.input?.kind === "text" ? <label className="admin-panel__field">{action.input.label}
      <input type="text" required={action.input.required} maxLength={action.input.name === "branch" ? 200 : 500}
        value={String(value ?? "")} disabled={busy}
        onChange={event => onChange(event.target.value)} />
    </label> : null}
    {action.input?.kind === "number" ? <label className="admin-panel__field">{action.input.label}
      <input type="number" min={action.input.min} max={action.input.max} value={Number(value)}
        disabled={busy} onChange={event => onChange(Number(event.target.value))} />
    </label> : null}
    {action.input?.kind === "runtime_target" ? <label className="admin-panel__field">{action.input.label}
      <select value={String(value)} disabled={busy} onChange={event => onChange(event.target.value)}>
        {action.input.options.map(option => <option key={option.key} value={option.key}>{option.label}</option>)}
      </select>
    </label> : null}
    <button type="button" className="admin-panel__action-btn" disabled={busy || !actionReady(action, value)}
      onClick={onChoose}>{action.label}</button>
  </span>;
}
