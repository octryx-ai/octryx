import { useLocale, type Locale } from "../../../i18n/index";
import type { WorkCodingPipelineConfig } from "../../work/workCodingPipelineTypes";
import { DEFAULT_STAGES } from "../codingPipelineForm";
import { checkDetail, checkName, EFFECT_TONES, type PipelineCheck } from "./codingRulesApi";
import { checksOf } from "./deliveryPipelineChecks";
import { pipelineText } from "./deliveryPipelineGerman";
import { stageLabel } from "./pipelineStageLabel";

// The built-in stages, shown until the Workspace has its own pipeline.
export function DefaultPipelineCard({ onCreate }: { onCreate: () => void }) {
  const locale = useLocale();
  return (
    <section className="admin-panel__card">
      <div className="admin-panel__section-header">
        <span>{`${pipelineText(locale, "Delivery pipeline")} · ${pipelineText(locale, "built-in default")}`}</span>
        <span className="work-badge work-badge--neutral">{pipelineText(locale, "default")}</span></div>
      <div className="coding-rules__stages">
        {DEFAULT_STAGES.map((stage, index) => <span key={stage.key}>{index ? <span className="coding-rules__arrow">→</span> : null}
          <span className={`coding-rules__stage ${stage.required ? "is-req" : ""}`}>{stageLabel(stage, locale)}</span></span>)}
      </div>
      <p className="admin-panel__hint">
        {pipelineText(locale, "Sessions run these built-in steps without checks until the Workspace has its own pipeline.")}</p>
      <div><button type="button" className="admin-panel__action-btn" onClick={onCreate}>
        {pipelineText(locale, "Create the Workspace pipeline")}</button></div>
    </section>
  );
}

export function PipelineCard({ config, onEditStages, onAddCheck, onRemoveCheck }: {
  config: WorkCodingPipelineConfig;
  onEditStages: () => void;
  onAddCheck: () => void;
  onRemoveCheck: (key: string) => void;
}) {
  const locale = useLocale();
  const name = config.project_id ? config.name : `${config.name} (${pipelineText(locale, "every Workspace")})`;
  return (
    <section className="admin-panel__card" data-testid="delivery-pipeline">
      <div className="admin-panel__section-header">
        <span>{`${pipelineText(locale, "Delivery pipeline")} · ${name}`}</span>
        <span className={`work-badge ${config.review_status === "reviewed" ? "work-badge--active" : "work-badge--neutral"}`}>
          {pipelineText(locale, config.review_status.replaceAll("_", " "))}</span>
      </div>
      <div className="coding-rules__stages">
        {config.stages.map((stage, index) => (
          <span key={String(stage.key)}>{index ? <span className="coding-rules__arrow">→</span> : null}
            <span className={`coding-rules__stage ${stage.required === false ? "" : "is-req"}`}>{stageLabel(stage, locale)}</span></span>
        ))}
        <button type="button" className="work-link" onClick={onEditStages}>{pipelineText(locale, "Edit stages")}</button>
      </div>
      <div className="admin-panel__section-header coding-rules__subhead"><span>{pipelineText(locale, "Checks on every change")}</span>
        <button type="button" className="admin-panel__action-btn" onClick={onAddCheck}>{`+ ${pipelineText(locale, "Add check")}`}</button></div>
      {checksOf(config).map((check) => (
        <PipelineCheckRow key={check.key} check={check} locale={locale} onRemove={() => onRemoveCheck(check.key)} />
      ))}
    </section>
  );
}

function PipelineCheckRow({ check, locale, onRemove }: { check: PipelineCheck; locale: Locale; onRemove: () => void }) {
  return (
    <div className="coding-rules__rule" data-testid="pipeline-check">
      <div><b>{checkName(check, locale)}</b><div className="work-sub">{checkDetail(check, locale)}</div></div>
      <span className="coding-rules__actions">
        <span className={`work-badge work-badge--${EFFECT_TONES[check.effect] ?? "neutral"}`}>{pipelineText(locale, check.effect)}</span>
        <button type="button" className="work-link" onClick={onRemove}>{pipelineText(locale, "Remove")}</button>
      </span>
    </div>
  );
}
