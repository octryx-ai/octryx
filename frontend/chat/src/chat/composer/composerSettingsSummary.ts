// The one line that stands for the folded message settings. Where the message runs comes first, an explicit workflow
// with its class next; a selection that cannot be used is named in words, so folding never hides it.
import type { WorkflowOption } from "../../chatOptionTypes";
import { runsOnOwnDevice, type ExecutionTarget } from "../../features/devices/executionTarget";
import { readableModelName } from "../../features/engines/modelNames";
import type { Locale } from "../../i18n/index";
import { shortRuntimeLabel } from "../chatOnboarding";
import { choiceCopy, thinkingText, workflowClassText, workflowTitleText } from "./composerChoiceCopy";
import type { ModelSelection } from "./modelSelection";
import type { RunDevice } from "./useRunDevice";
import { workflowClass } from "./workflowClass";

export type SettingsSummary = {
  place: string;
  details: string[];
  title: string;
  attention: string | null;
};

type SummaryInput = {
  target: ExecutionTarget;
  device: RunDevice;
  model: ModelSelection;
  workflowOptions: WorkflowOption[];
  selectedWorkflowKey: string;
  workflowLabel: string;
  thinkingLevel: string;
  locale: Locale;
};

type Fact = { label: string; value: string; shown?: string };

const line = (fact: Fact) => `${fact.label}: ${fact.value}`;
const shown = (fact: Fact) => fact.shown ?? fact.value;

function deviceSummary({ target, device, thinkingLevel, locale }: SummaryInput & { target: Extract<ExecutionTarget, { kind: "device" }> }): SettingsSummary {
  const copy = choiceCopy(locale);
  const ownDevice = runsOnOwnDevice(target);
  const place = ownDevice ? device.name || copy.yourDevice : copy.server;
  const thinking = thinkingText(thinkingLevel, locale);
  const facts: Fact[] = [
    // The pool picks the folder itself.
    ...(ownDevice || target.folder ? [{ label: copy.folder, value: target.folder || copy.noFolder }] : []),
    { label: copy.profile, value: target.profile, shown: `${copy.profile}: ${target.profile}` },
    ...(target.model ? [{ label: copy.model, value: readableModelName(target.model) }] : []),
    { label: copy.thinking, value: thinking, shown: `${copy.thinking}: ${thinking}` },
  ];
  return {
    place,
    details: facts.map(shown),
    title: [line({ label: copy.runsOn, value: place }), ...facts.map(line)].join("\n"),
    attention: device.unlisted ? copy.deviceUnlisted : null,
  };
}

function workflowFact({ workflowOptions, selectedWorkflowKey, workflowLabel, locale }: SummaryInput): Fact {
  const copy = choiceCopy(locale);
  if (!selectedWorkflowKey) return { label: copy.workflow, value: workflowLabel };
  const option = workflowOptions.find((entry) => entry.key === selectedWorkflowKey);
  if (!option) return { label: copy.workflow, value: selectedWorkflowKey };
  const classText = workflowClassText(workflowClass(option), locale);
  const title = workflowTitleText(option, workflowOptions, locale);
  return { label: copy.workflow, value: classText ? `${title} (${classText})` : title };
}

export function composerSettingsSummary(input: SummaryInput): SettingsSummary {
  if (input.target.kind === "device") return deviceSummary({ ...input, target: input.target });
  const { model, workflowOptions, selectedWorkflowKey, workflowLabel, thinkingLevel, locale } = input;
  const copy = choiceCopy(locale);
  const workflow = workflowFact(input);
  const thinking = thinkingText(thinkingLevel, locale);
  const facts: Fact[] = [
    workflow,
    { label: copy.model, value: model.label, shown: shortRuntimeLabel(model.label) },
    { label: copy.thinking, value: thinking, shown: `${copy.thinking}: ${thinking}` },
  ];
  // Automatic workflow choice is the default; it stays in the tooltip and does not repeat the model's "Automatic".
  const automaticWorkflow = !selectedWorkflowKey && workflowLabel === copy.automatic;
  // Options that are not loaded prove nothing about the selection.
  const workflowMissing = Boolean(selectedWorkflowKey) && workflowOptions.length > 0
    && !workflowOptions.some((entry) => entry.key === selectedWorkflowKey);
  const problems = [workflowMissing ? copy.workflowUnavailable : "", model.usable ? "" : model.explanation].filter(Boolean);
  return {
    place: copy.server,
    details: facts.slice(automaticWorkflow ? 1 : 0).map(shown),
    title: [line({ label: copy.runsOn, value: copy.server }), ...facts.map(line)].join("\n"),
    attention: problems.length > 0 ? problems.join(" ") : null,
  };
}
