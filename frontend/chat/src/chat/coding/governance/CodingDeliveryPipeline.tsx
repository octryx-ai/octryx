import { useState } from "react";

import { CodingPipelineDrawer } from "../CodingPipelineDrawer";
import { DEFAULT_REVIEW_STATUS, knownValueOptions } from "../codingGovernanceForm";
import { EMPTY_PIPELINE_FORM, pipelineFormFromConfig, type PipelineForm } from "../codingPipelineForm";
import { AddCheckPanel } from "./AddCheckPanel";
import { DefaultPipelineCard, PipelineCard } from "./DeliveryPipelineCards";
import { pipelineText } from "./deliveryPipelineGerman";
import { useDeliveryPipelines } from "./useDeliveryPipelines";
import "./codingRules.css";
import { useLocale } from "../../../i18n/index";
import { LoadingState } from "../../../layout/LoadingState";

// Coding → Delivery → Delivery pipeline: the stages every change runs through and the checks
// on every change. Denials of paths and commands are policies.
export function CodingDeliveryPipeline({ workspaceId }: { workspaceId: string }) {
  const locale = useLocale();
  const { configs, adding, setAdding, error: problem, refresh, addCheck, removeCheck } = useDeliveryPipelines(workspaceId);
  const [drawer, setDrawer] = useState<PipelineForm | null>(null);
  const error = problem ? pipelineText(locale, problem) : null;

  if (!configs) {
    return error ? <div className="work-area__error">{error}</div>
      : <LoadingState label={pipelineText(locale, "the delivery pipeline")} variant="page" />;
  }
  const addingTo = adding ? configs.find((config) => config.id === adding.configId) : undefined;
  return (
    <div className="coding-rules">
      {configs.length === 0 ? (
        <DefaultPipelineCard onCreate={() => setDrawer({ ...EMPTY_PIPELINE_FORM, name: "Workspace default", project_id: workspaceId })} />
      ) : configs.map((config) => (
        <PipelineCard key={config.id} config={config}
          onEditStages={() => setDrawer(pipelineFormFromConfig(config))}
          onAddCheck={() => setAdding({ configId: config.id, draft: { type: "pr_size_threshold", effect: "review", value: "" } })}
          onRemoveCheck={(key) => void removeCheck(config, key)} />
      ))}
      {adding ? (
        <AddCheckPanel pipelineName={addingTo?.name} draft={adding.draft} error={error}
          onChange={(draft) => setAdding({ ...adding, draft })}
          onAdd={() => { if (addingTo) void addCheck(addingTo, adding.draft); }}
          onClose={() => setAdding(null)} />
      ) : null}
      {error && !adding ? <div className="work-area__error" role="alert">{error}</div> : null}
      {drawer ? (
        <CodingPipelineDrawer initial={drawer} reviewStatusOptions={knownValueOptions(DEFAULT_REVIEW_STATUS, configs.map((config) => config.review_status))} onClose={() => setDrawer(null)}
          onSaved={() => { setDrawer(null); void refresh(); }} />
      ) : null}
    </div>
  );
}
