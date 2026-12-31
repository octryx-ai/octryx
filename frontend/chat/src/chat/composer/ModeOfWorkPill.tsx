import { useLocale, type Locale } from "../../i18n/index";
import { WorkflowIcon } from "../ChatShellIcons";
import type { ComposerShellProps } from "../composerShellTypes";
import { choiceCopy, workflowClassText, workflowStepsLine, workflowTitleText } from "./composerChoiceCopy";
import { workflowClass } from "./workflowClass";

type ModeOfWorkPillProps = Pick<
  ComposerShellProps,
  | "composerDisabled"
  | "workflowOptions"
  | "selectedWorkflowKey"
  | "setSelectedWorkflowKey"
  | "workflowPillLabel"
  | "selectedWorkflowCapability"
>;

// The display names the explicit choice, or — for Automatic — what the
// platform or model chose and why (workflowPillLabel carries that reason).
function pillText({ workflowOptions, selectedWorkflowKey, workflowPillLabel }: ModeOfWorkPillProps, locale: Locale) {
  const copy = choiceCopy(locale);
  const selectedOption = workflowOptions.find((option) => option.key === selectedWorkflowKey);
  const explicitTitle = selectedWorkflowKey
    ? (selectedOption ? workflowTitleText(selectedOption, workflowOptions, locale) : selectedWorkflowKey)
    : null;
  const displayLabel = explicitTitle ?? (workflowPillLabel || copy.automatic);
  // The selected workflow's class badge and its steps (strict | guided) in the tooltip.
  const selectedClass = selectedWorkflowKey ? workflowClass(selectedOption) : "";
  const stepsText = workflowStepsLine(selectedOption, locale);
  const tooltip = [copy.workflowForNext(displayLabel), stepsText].filter(Boolean).join("\n");
  return { displayLabel, selectedOption, selectedClass, stepsText, tooltip };
}

function ModeBadge({ selectedClass, capability, locale }: {
  selectedClass: string;
  capability: ModeOfWorkPillProps["selectedWorkflowCapability"];
  locale: Locale;
}) {
  const copy = choiceCopy(locale);
  return selectedClass ? (
    <span className={`composer-pill__badge composer-pill__badge--${selectedClass}`} data-workflow-class={selectedClass}>
      {workflowClassText(selectedClass, locale)}
    </span>
  ) : capability ? (
    <span className={`composer-pill__badge composer-pill__badge--${capability}`}>
      {capability === "diagnosis" ? copy.diagnosis : copy.change}
    </span>
  ) : null;
}

function WorkflowChoices({ workflowOptions, selectedWorkflowKey, locale }:
  Pick<ModeOfWorkPillProps, "workflowOptions" | "selectedWorkflowKey"> & { locale: Locale }) {
  const copy = choiceCopy(locale);
  const missing = selectedWorkflowKey && !workflowOptions.some((option) => option.key === selectedWorkflowKey);
  return (
    <optgroup label={copy.workflows}>
      <option value="">{copy.automatic}</option>
      {missing ? (
        <option value={selectedWorkflowKey} disabled>
          {selectedWorkflowKey} · {copy.unavailableHere}
        </option>
      ) : null}
      {workflowOptions.map((option) => (
        <option key={option.key} value={option.key}>
          {workflowTitleText(option, workflowOptions, locale)}
          {option.selection === "no_workflow"
            ? ""
            : ` · ${workflowClassText(workflowClass(option), locale) || copy.change}`}
        </option>
      ))}
    </optgroup>
  );
}

// One workflow control: a single pill shows what
// applies to the next turn — "Automatic", what the platform or the model chose
// with its reason, or the explicit choice — and is itself the select. There is
// no second chip or "Advanced" disclosure, so the state is never shown twice.
export function ModeOfWorkPill(props: ModeOfWorkPillProps) {
  const {
    composerDisabled,
    workflowOptions,
    selectedWorkflowKey,
    setSelectedWorkflowKey,
    selectedWorkflowCapability,
  } = props;
  const locale = useLocale();
  const copy = choiceCopy(locale);
  const { displayLabel, selectedOption, selectedClass, stepsText, tooltip } = pillText(props, locale);

  return (
    <label
      className={`composer-pill composer-pill--workflow${selectedWorkflowKey ? " composer-pill--explicit" : ""}`}
      title={tooltip}
      data-testid="composer-workflow-chip"
    >
      <span className="composer-pill__display">
        <WorkflowIcon />
        {/* A caption names the choice, so "Automatic" here never reads like the model pill's. */}
        <span className="composer-pill__caption">{copy.workflow}</span>
        <span className="composer-pill__text">{displayLabel}</span>
        <ModeBadge selectedClass={selectedClass} capability={selectedWorkflowCapability} locale={locale} />
        {stepsText ? (
          <span className="composer-pill__revision" data-workflow-steps="">
            {`· ${copy.stepCount(selectedOption?.steps?.length ?? 0)}`}
          </span>
        ) : null}
      </span>
      <select
        aria-label={copy.workflow}
        value={selectedWorkflowKey}
        disabled={composerDisabled}
        onChange={(event) => setSelectedWorkflowKey(event.target.value)}
      >
        <WorkflowChoices workflowOptions={workflowOptions} selectedWorkflowKey={selectedWorkflowKey} locale={locale} />
      </select>
    </label>
  );
}
