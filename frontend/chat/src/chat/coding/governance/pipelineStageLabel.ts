import type { Locale } from "../../../i18n/index";
import { DEFAULT_STAGES } from "../codingPipelineForm";
import { pipelineText } from "./deliveryPipelineGerman";

/** A stage's shown name. Labels are saved with the pipeline, so only an unchanged built-in label is translated. */
export function stageLabel(stage: { key?: unknown; label?: unknown }, locale: Locale): string {
  const label = String(stage.label ?? stage.key);
  const builtIn = DEFAULT_STAGES.some((entry) => entry.key === stage.key && entry.label === label);
  return builtIn ? pipelineText(locale, label) : label;
}
