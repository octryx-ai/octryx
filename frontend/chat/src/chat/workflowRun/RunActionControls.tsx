import { useState } from "react";

import { ActionMenu } from "../../features/workflowSurfaces/ActionMenu";
import { actionReady } from "../../features/workflowRun/workflowRunRequests";
import { type RunAction, type RunActionInput, type RunActionValue } from "../../features/workflowRun/workflowRunTypes";

type RunActionControlsProps = {
  actions: RunAction[];
  primary: RunAction | null;
  inputs: Record<string, number | string>;
  setInput: (key: string, value: number | string) => void;
  valueOf: (action: RunAction) => RunActionValue;
  busy: boolean;
  onChoose: (action: RunAction) => void;
  // The run's name for the ⋯ menu ("More actions for Login fix").
  objectName: string;
};

type InputOf<Kind extends RunActionInput["kind"]> = Extract<RunActionInput, { kind: Kind }>;
type ActionFieldProps<Kind extends RunActionInput["kind"]> = {
  input: InputOf<Kind>;
  value: number | string;
  onChange: (value: number | string) => void;
};

function NumberActionField({ input, value, onChange }: ActionFieldProps<"number">) {
  return (
    <label className="workflow-run-banner__input">
      <span>{input.label}</span>
      <input
        className="admin-panel__input"
        type="number"
        min={input.min}
        max={input.max}
        value={value}
        onChange={(event) => onChange(Number(event.target.value))}
      />
    </label>
  );
}

function TextActionField({ input, value, onChange }: ActionFieldProps<"text">) {
  const limit = input.max_length ?? (input.name === "branch" ? 200 : 500);
  return (
    <label className="workflow-run-banner__input workflow-run-banner__input--text">
      <span>{input.label}</span>
      {limit > 500 ? (
        // The product owner's answers to the agent (ticket delivery): several lines, up to the server's limit.
        <textarea
          className="admin-panel__input"
          rows={6}
          maxLength={limit}
          required={input.required}
          value={String(value)}
          onChange={(event) => onChange(event.target.value)}
        />
      ) : (
        <input
          className="admin-panel__input"
          type="text"
          maxLength={limit}
          required={input.required}
          value={String(value)}
          onChange={(event) => onChange(event.target.value)}
        />
      )}
    </label>
  );
}

function RuntimeTargetField({ input, value, onChange }: ActionFieldProps<"runtime_target">) {
  return (
    <label className="workflow-run-banner__input workflow-run-banner__input--select">
      <span>{input.label}</span>
      <select
        className="admin-panel__input"
        value={String(value)}
        onChange={(event) => onChange(event.target.value)}
      >
        {input.options.map((option) => (
          <option key={option.key} value={option.key}>
            {option.label}
          </option>
        ))}
      </select>
    </label>
  );
}

function ActionInput({ action, inputs, setInput }: Pick<RunActionControlsProps, "inputs" | "setInput"> & { action: RunAction }) {
  const input = action.input;
  if (!input) return null;
  const value = inputs[action.key] ?? input.default;
  const onChange = (next: number | string) => setInput(action.key, next);
  if (input.kind === "number") return <NumberActionField input={input} value={value} onChange={onChange} />;
  if (input.kind === "text") return <TextActionField input={input} value={value} onChange={onChange} />;
  if (input.kind === "runtime_target") return <RuntimeTargetField input={input} value={value} onChange={onChange} />;
  return null;
}

// The run's actions inside the bar's details (product inventory): the next action is the one primary
// button, the others neutral; destructive ones sit in a ⋯ menu and show their field (a reason) only once chosen.
export function RunActionControls({ actions, primary, inputs, setInput, valueOf, busy, onChoose, objectName }: RunActionControlsProps) {
  const [chosenDanger, setChosenDanger] = useState<string | null>(null);
  const plain = actions.filter((action) => action.tone !== "danger");
  const danger = actions.filter((action) => action.tone === "danger");
  const pending = danger.find((action) => action.key === chosenDanger) ?? null;
  if (!actions.length) return null;
  return (
    <div className="workflow-run-banner__actions" role="group" aria-label="Run actions">
      {plain.map((action) => (
        <span key={action.key} className="workflow-run-banner__action">
          <ActionInput action={action} inputs={inputs} setInput={setInput} />
          <button
            type="button"
            className={`work-area__button${action === primary ? " work-area__button--primary" : ""}`}
            disabled={busy || !actionReady(action, valueOf(action))}
            onClick={() => onChoose(action)}
          >
            {action.label}
          </button>
        </span>
      ))}
      {danger.length ? (
        <ActionMenu
          row={{ objectName }}
          items={danger.map((action) => ({
            label: action.label,
            danger: true,
            disabled: busy,
            onSelect: () => (action.input ? setChosenDanger(action.key) : onChoose(action)),
          }))}
        />
      ) : null}
      {pending ? (
        <span className="workflow-run-banner__action workflow-run-banner__pending" data-testid="workflow-run-danger-confirm">
          <ActionInput action={pending} inputs={inputs} setInput={setInput} />
          <button
            type="button"
            className="work-area__button workflow-run-banner__danger"
            disabled={busy || !actionReady(pending, valueOf(pending))}
            onClick={() => {
              onChoose(pending);
              setChosenDanger(null);
            }}
          >
            {pending.label}
          </button>
          <button type="button" className="work-area__button" onClick={() => setChosenDanger(null)}>
            Cancel
          </button>
        </span>
      ) : null}
    </div>
  );
}
