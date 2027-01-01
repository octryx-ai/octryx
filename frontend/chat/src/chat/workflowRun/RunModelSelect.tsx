import type { RuntimeTarget } from "../../features/workflowRun/runtimeTargetModel";
import { useRunModelChoices } from "../../features/workflowRun/useRunModelChoices";
import "../work/workItemsLean.css";

// "Model" in the run start box and the chat's start card.
export function RunModelSelect({ id, projectId, engine, target, value, onChange, error }: {
  id: string;
  projectId: string;
  engine: string;
  target: RuntimeTarget | null;
  value: string;
  onChange: (model: string) => void;
  error?: string | null;
}) {
  const { options, disabled, line, hint: listHint } = useRunModelChoices(projectId, engine, target, value, onChange);
  const hint = error ?? listHint;
  return (
    <div className="admin-panel__field">
      <label htmlFor={id}>Model</label>
      <select id={id} className="admin-panel__input work-run-start__target" value={value} data-testid="work-run-model"
        disabled={disabled} aria-invalid={error ? true : undefined} onChange={(event) => onChange(event.target.value)}>
        {options.map((option) => <option key={option.value || "auto"} value={option.value}>{option.label}</option>)}
      </select>
      {line ? <p className="work-run-start__hint" data-testid="work-run-model-route">{line}</p> : null}
      {hint ? (
        <p className={`work-run-start__hint${error ? " work-run-start__hint--error" : ""}`} role={error ? "alert" : undefined}>
          {hint}
        </p>
      ) : null}
    </div>
  );
}
