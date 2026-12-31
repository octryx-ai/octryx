import { useLocale } from "../../i18n/index";
import { listHasValue, toggleListValue } from "./codingGovernanceForm";
import { AdvancedJson, DrawerSection, GovernanceDrawer } from "./CodingGovernanceKit";
import { CheckboxField, JsonField, KnownValues, TextField } from "./codingGovernanceFields";
import { PIPELINE_JSON_HELP, pipelineStageRows, type PipelineForm } from "./codingPipelineForm";
import { pipelineText } from "./governance/deliveryPipelineGerman";
import { stageLabel } from "./governance/pipelineStageLabel";
import { useCodingPipelineForm } from "./useCodingPipelineForm";

type PipelineSectionProps = {
  form: PipelineForm;
  update: (patch: Partial<PipelineForm>) => void;
};

function PipelineDetailsSection({ form, update, reviewStatusOptions }: PipelineSectionProps & { reviewStatusOptions: string[] }) {
  const locale = useLocale();
  return (
    <DrawerSection>
      <TextField label={pipelineText(locale, "Name")} value={form.name} onChange={(name) => update({ name })} required />
      <TextField label={pipelineText(locale, "Description")} value={form.description}
        onChange={(description) => update({ description })} multiline />
      <TextField
        label={pipelineText(locale, "Review status")}
        value={form.review_status}
        onChange={(review_status) => update({ review_status })}
        listId="coding-pipeline-review-status"
        help={pipelineText(locale, "Your team's review state for this pipeline. Stored as text; new pipelines start as needs_review.")}
      />
      <KnownValues id="coding-pipeline-review-status" values={reviewStatusOptions} />
      <CheckboxField label={pipelineText(locale, "Active")} checked={form.is_active} onChange={(is_active) => update({ is_active })}
        help={pipelineText(locale, "A pipeline run without an explicit pipeline uses the most recently updated active one.")} />
    </DrawerSection>
  );
}

function PipelineStepsSection({ form, update }: PipelineSectionProps) {
  const locale = useLocale();
  const stages = pipelineStageRows(form.stages);
  return (
    <DrawerSection title={pipelineText(locale, "Steps")}>
      {stages ? (
        <ol className="coding-gov-steps">
          {stages.map((stage) => (
            <li key={stage.key}>
              <CheckboxField
                label={stageLabel(stage, locale)}
                checked={listHasValue(form.required_stage_keys, stage.key)}
                onChange={(checked) => update({ required_stage_keys: toggleListValue(form.required_stage_keys, stage.key, checked) })}
              />
            </li>
          ))}
        </ol>
      ) : (
        <p className="coding-gov-error">
          {pipelineText(locale, "The steps cannot be shown until the stages JSON under Advanced (JSON) is fixed.")}</p>
      )}
      <p className="coding-gov-help">
        {pipelineText(locale, "Checked steps are saved as the pipeline's required steps. Add, remove or reorder steps in the stages JSON.")}</p>
    </DrawerSection>
  );
}

function PipelineJsonSection({ form, update, jsonInvalid }: PipelineSectionProps & { jsonInvalid: boolean }) {
  const locale = useLocale();
  return (
    <DrawerSection>
      <AdvancedJson hasError={jsonInvalid}
        intro={pipelineText(locale, "The step definitions and run controls behind the form. Leave the defaults if unsure.")}>
        <JsonField label={pipelineText(locale, "Stages")} help={pipelineText(locale, PIPELINE_JSON_HELP.stages)} kind="objectList"
          value={form.stages} onChange={(stagesText) => update({ stages: stagesText })} />
        <JsonField label={pipelineText(locale, "Controls")} help={pipelineText(locale, PIPELINE_JSON_HELP.controls)} kind="object"
          value={form.controls} onChange={(controls) => update({ controls })} />
      </AdvancedJson>
    </DrawerSection>
  );
}

export function CodingPipelineDrawer({
  initial,
  reviewStatusOptions,
  onClose,
  onSaved,
}: {
  initial: PipelineForm;
  reviewStatusOptions: string[];
  onClose: () => void;
  onSaved: () => void;
}) {
  const locale = useLocale();
  const { form, update, jsonInvalid, saving, error, save } = useCodingPipelineForm(initial, onSaved);
  return (
    <GovernanceDrawer
      eyebrow={pipelineText(locale, form.id ? "Edit pipeline" : "New pipeline")}
      title={form.name || pipelineText(locale, "Coding pipeline")}
      submitLabel={pipelineText(locale, form.id ? "Save pipeline" : "Create pipeline")}
      saving={saving}
      error={error ? pipelineText(locale, error) : null}
      dirty={form !== initial}
      onSubmit={() => void save()}
      onClose={onClose}
    >
      <PipelineDetailsSection form={form} update={update} reviewStatusOptions={reviewStatusOptions} />
      <PipelineStepsSection form={form} update={update} />
      <PipelineJsonSection form={form} update={update} jsonInvalid={jsonInvalid} />
    </GovernanceDrawer>
  );
}
