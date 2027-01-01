import { useId, type ReactNode } from "react";

import { useLocale } from "../../i18n/index";
import { BrainIcon } from "../ChatShellIcons";
import { ModeOfWorkPill } from "./ModeOfWorkPill";
import { modelOptionDisabled, modelOptionText, type ModelSelection } from "./modelSelection";
import { shortRuntimeLabel } from "../chatOnboarding";
import type { ComposerShellProps } from "../composerShellTypes";
import { THINKING_SWITCH } from "../../features/composer/thinkingSwitch";
import { choiceCopy, thinkingText, thinkingTitle } from "./composerChoiceCopy";

export type ComposerRoutingPillsProps = Pick<
  ComposerShellProps,
  | "composerDisabled"
  | "selectedRuntimeTargetId"
  | "setSelectedRuntimeTargetId"
  | "runtimeOptions"
  | "selectedThinkingLevel"
  | "setSelectedThinkingLevel"
  | "workflowOptions"
  | "selectedWorkflowKey"
  | "setSelectedWorkflowKey"
  | "workflowPillLabel"
  | "selectedWorkflowCapability"
> & {
  model: ModelSelection;
  // The "Run on" control; with a device target the Server-only pills hide.
  runOn?: ReactNode;
  hideServerOnly?: boolean;
};

function ModelPill({ composerDisabled, selectedRuntimeTargetId, setSelectedRuntimeTargetId, runtimeOptions, model, noteId }:
  Pick<ComposerRoutingPillsProps, "composerDisabled" | "selectedRuntimeTargetId" | "setSelectedRuntimeTargetId"
    | "runtimeOptions" | "model"> & { noteId: string }) {
  const locale = useLocale();
  const copy = choiceCopy(locale);
  return (
    <label className="composer-pill composer-pill--runtime" title={`${copy.model}: ${model.label}\n${model.explanation}`}
      data-testid="composer-model-pill">
      <span className="composer-pill__display">
        <BrainIcon />
        <span className="composer-pill__caption">{copy.model}</span>
        <span className="composer-pill__text">{shortRuntimeLabel(model.label)}</span>
      </span>
      <select
        aria-label={copy.model}
        aria-describedby={noteId}
        value={selectedRuntimeTargetId}
        disabled={composerDisabled}
        onChange={(event) => setSelectedRuntimeTargetId(event.target.value)}
      >
        {model.missing ? <option value={selectedRuntimeTargetId} disabled>{model.label}</option> : null}
        {runtimeOptions.map((option) => (
          <option key={option.value || "automatic"} value={option.value} disabled={modelOptionDisabled(option)}>
            {modelOptionText(option, locale)}
          </option>
        ))}
      </select>
    </label>
  );
}

// Workflow / model / thinking / run location inside the message settings: one control per choice. The Workspace is the
// active one of the global switch (no composer select); the model pill reads "Automatic · <model>" from the server's
// runtime options.
export function ComposerRoutingPills(props: ComposerRoutingPillsProps) {
  const { runOn, hideServerOnly = false, composerDisabled, model, selectedThinkingLevel, setSelectedThinkingLevel } = props;
  const locale = useLocale();
  const copy = choiceCopy(locale);
  const modelNoteId = useId();
  return (
    <div className="composer__command-controls">
      {hideServerOnly ? null : (
        <ModeOfWorkPill
          composerDisabled={composerDisabled}
          workflowOptions={props.workflowOptions}
          selectedWorkflowKey={props.selectedWorkflowKey}
          setSelectedWorkflowKey={props.setSelectedWorkflowKey}
          workflowPillLabel={props.workflowPillLabel}
          selectedWorkflowCapability={props.selectedWorkflowCapability}
        />
      )}
      {hideServerOnly ? null : (
        <ModelPill
          composerDisabled={composerDisabled}
          selectedRuntimeTargetId={props.selectedRuntimeTargetId}
          setSelectedRuntimeTargetId={props.setSelectedRuntimeTargetId}
          runtimeOptions={props.runtimeOptions}
          model={model}
          noteId={modelNoteId}
        />
      )}
      <div className="composer-switch" role="group" aria-label={copy.thinking}>
        <span className="composer-switch__caption" aria-hidden="true">{copy.thinking}</span>
        {THINKING_SWITCH.map((option) => (
          <button
            key={option.value}
            type="button"
            className={`composer-switch__option${selectedThinkingLevel === option.value ? " is-active" : ""}`}
            aria-pressed={selectedThinkingLevel === option.value}
            title={thinkingTitle(option.value, locale)}
            disabled={composerDisabled}
            onClick={() => setSelectedThinkingLevel(option.value)}
          >
            {thinkingText(option.value, locale)}
          </button>
        ))}
      </div>
      {runOn}
      {hideServerOnly ? null : (
        <span id={modelNoteId} className="composer-route-note">{model.explanation}</span>
      )}
    </div>
  );
}
