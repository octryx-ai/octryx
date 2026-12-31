// Start a run for a task from the phone (runs could not be started from the phone): the workflow (proposed
// from the task's kind and state), where it runs (the Server or one of the person's own Macs) and, if needed, the
// repository. The body is the web's (`startRunBody`); the platform checks the Workspace scope first and refuses a
// device that is not the person's own.

import { useEffect, useState } from "react";
import type { RuntimeTargetChoices } from "../features/workflowRun/runtimeTargetModel";
import { startRunBody } from "../features/workflowRun/workflowRunRequests";
import { startRun } from "./mobileApi";
import { type MobileError } from "./mobileSession";
import { runRefusalText, suggestWorkflow, type Case, type StartableFlow } from "./mobileTasksModel";
import { useRunStartChoices } from "./useRunStartChoices";

type RunStartProps = {
  item: Case;
  issueType: string;
  onStarted: (runId: string) => void;
};

function LoadFailure({ text, onReload }: { text: string; onReload: () => void }) {
  return (
    <div className="m-empty">
      <p className="m-error" role="alert">{text}</p>
      <button type="button" className="m-secondary" onClick={onReload}>Reload</button>
    </div>
  );
}

function WorkflowField({ flows, workflow, setWorkflow }: {
  flows: StartableFlow[];
  workflow: string;
  setWorkflow: (workflow: string) => void;
}) {
  return (
    <label>
      <span>Workflow</span>
      <select className="m-run-start__control" value={workflow} onChange={(event) => setWorkflow(event.target.value)}>
        {flows.map((flow) => (
          <option key={flow.key} value={flow.key}>
            {flow.title}
          </option>
        ))}
      </select>
    </label>
  );
}

function RunsOnField({ options, targetKey, setTarget }: {
  options: RuntimeTargetChoices["options"];
  targetKey: string;
  setTarget: (target: string) => void;
}) {
  return (
    <label>
      <span>Runs on</span>
      <select className="m-run-start__control" value={targetKey} onChange={(event) => setTarget(event.target.value)}>
        {options.map((option) => (
          <option key={option.key} value={option.key}>
            {option.label}
            {option.online === false ? " (offline)" : ""}
          </option>
        ))}
      </select>
    </label>
  );
}

function RepositoryField({ repository, setRepository }: { repository: string; setRepository: (repository: string) => void }) {
  return (
    <details>
      <summary className="m-muted">Repository (optional)</summary>
      <input className="m-run-start__control"
        aria-label="Repository"
        placeholder="Use the task’s default repository or enter a repository reference"
        value={repository}
        onChange={(event) => setRepository(event.target.value)}
      />
    </details>
  );
}

/** The chosen workflow, place and repository, and starting the run with them. */
function useRunStart({ item, issueType, onStarted }: RunStartProps, flows: StartableFlow[] | null, targets: RuntimeTargetChoices | null) {
  const [workflow, setWorkflow] = useState("");
  const [target, setTarget] = useState("");
  const [repository, setRepository] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    if (flows && !workflow) setWorkflow(suggestWorkflow(flows, item.state, issueType, item.source));
  }, [flows, workflow, item.state, item.source, issueType]);

  const targetKey = target || (targets?.default ?? "");
  const chosen = targets?.options.find((option) => option.key === targetKey) ?? null;

  const start = async () => {
    if (!workflow || !targets || busy) return;
    setBusy(true);
    setError("");
    try {
      const answer = await startRun(startRunBody(workflow, item.id, repository, "", chosen?.target ?? null));
      const runId = String((answer.run as { id?: unknown } | null)?.id ?? "");
      if (runId) onStarted(runId);
      else setError("The platform did not name the started run. Check Runs before you start it again.");
    } catch (reason) {
      setError(runRefusalText((reason as MobileError).code));
    } finally {
      setBusy(false);
    }
  };
  return { workflow, setWorkflow, targetKey, setTarget, chosen, repository, setRepository, busy, error, start };
}

export function RunStart(props: RunStartProps) {
  const { flows, targets, failed, reload } = useRunStartChoices(props.item.projectId);
  const { workflow, setWorkflow, targetKey, setTarget, chosen, repository, setRepository, busy, error, start } =
    useRunStart(props, flows, targets);
  const options = targets?.options ?? [];

  if (flows === null && failed.flows) return <LoadFailure text="The workflows could not be loaded." onReload={reload} />;
  if (flows === null) return <p className="m-muted">Loading the workflows…</p>;
  if (flows.length === 0)
    return <p className="m-muted">This Workspace has no workflow a run can start. An admin publishes one in the web.</p>;
  return (
    <section className="m-panel m-run-start">
      <span className="m-eyebrow">Start a run</span>
      <WorkflowField flows={flows} workflow={workflow} setWorkflow={setWorkflow} />
      {!targets && !failed.targets && <p className="m-muted">Loading where this run can work…</p>}
      {!targets && failed.targets && (
        <LoadFailure text="Where this run can work could not be loaded, so it cannot start yet." onReload={reload} />
      )}
      {options.length > 0 && <RunsOnField options={options} targetKey={targetKey} setTarget={setTarget} />}
      {chosen?.help && <p className="m-muted">{chosen.help}</p>}
      <RepositoryField repository={repository} setRepository={setRepository} />
      <button type="button" className="m-primary m-wide" disabled={!workflow || !targets || busy} onClick={() => void start()}>
        {busy ? "Starting…" : "Start run"}
      </button>
      {error && <p className="m-error" role="alert">{error}</p>}
    </section>
  );
}
