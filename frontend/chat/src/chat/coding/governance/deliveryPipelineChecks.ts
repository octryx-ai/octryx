// The checks on a delivery pipeline and the draft of a new one.
import type { WorkCodingPipelineConfig } from "../../work/workCodingPipelineTypes";
import type { PipelineCheck } from "./codingRulesApi";

export type NewCheck = { type: string; effect: PipelineCheck["effect"]; value: string };

export const VALUE_FIELD: Record<string, { key: string; label: string; numeric: boolean } | undefined> = {
  pr_size_threshold: { key: "max_changed_lines", label: "Changed lines", numeric: true },
  file_line_threshold: { key: "max_file_lines", label: "Lines per file", numeric: true },
  branch_commit_naming: { key: "branch_pattern", label: "Branch pattern", numeric: false },
};

export function checksOf(config: WorkCodingPipelineConfig): PipelineCheck[] {
  const checks = (config as { checks?: PipelineCheck[] }).checks ?? (config.controls?.checks as PipelineCheck[] | undefined);
  return Array.isArray(checks) ? checks : [];
}

/** The check a draft stands for, or what is still missing in it. */
export function checkFromDraft(draft: NewCheck) {
  const field = VALUE_FIELD[draft.type];
  const value = field ? (field.numeric ? Number(draft.value) : draft.value.trim()) : null;
  if (field && (value === "" || (field.numeric && !Number.isFinite(value)))) {
    return { problem: `Enter the ${field.label.toLowerCase()}.` };
  }
  return { check: { type: draft.type, effect: draft.effect, rule: field ? { [field.key]: value } : {} } };
}
