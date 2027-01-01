import { issuePack, incidentPack } from "../../../providers/workSources";
import { providerNames } from "../../../providers/presentation";
import type { WorkItem } from "../workItemTypes";

// Where a Work Item comes from (`source_type`). An item without one belongs to no vendor.
export const SOURCE_PLATFORM = "platform";
export const SOURCE_UNKNOWN = "unknown";

type SourceType = string | null | undefined;
type Sourced = Pick<WorkItem, "source_type">;

const SOURCE_LABEL: Record<string, string> = { ...providerNames,
  platform: "Platform", custom_rest: "Custom REST", unknown: "Unknown source",
};

const sourceKey = (sourceType: SourceType): string => String(sourceType || "").trim().toLowerCase() || SOURCE_UNKNOWN;

/** The system's name for a `source_type`; one without a name here keeps its value. */
export function sourceLabel(sourceType: SourceType): string {
  const value = sourceKey(sourceType);
  return SOURCE_LABEL[value] ?? value;
}

export function sourceInText(sourceType: SourceType): string {
  return sourceKey(sourceType) === SOURCE_UNKNOWN ? "the source" : sourceLabel(sourceType);
}

export function sourceAtStart(sourceType: SourceType): string {
  const name = sourceInText(sourceType);
  return name.charAt(0).toUpperCase() + name.slice(1);
}

export const isNamedSource = (sourceType: SourceType): boolean =>
  ![SOURCE_UNKNOWN, SOURCE_PLATFORM].includes(sourceKey(sourceType));

/** The source before a noun ("source filter", "source filter"). */
export function sourceBeforeNoun(sourceType: SourceType): string {
  return sourceKey(sourceType) === SOURCE_UNKNOWN ? "source" : sourceLabel(sourceType);
}

/** The detail's tab and section: a named external system, else just "Source". */
export function sourceTabLabel(sourceType: SourceType): string {
  return [SOURCE_UNKNOWN, SOURCE_PLATFORM].includes(sourceKey(sourceType)) ? "Source" : sourceLabel(sourceType);
}

export const isIncidentSource = (item: Sourced): boolean => sourceKey(item.source_type) === incidentPack?.key;
export const isIssueSource = (item: Sourced): boolean => sourceKey(item.source_type) === issuePack?.key;
export const isNativeSource = (sourceType: SourceType): boolean => sourceKey(sourceType) === SOURCE_PLATFORM;

/** The source filter's options: every source present, as `{value: label}`. */
export function sourceFilterOptions(items: Sourced[]): { values: string[]; labels: Record<string, string> } {
  const values = Array.from(new Set(items.map((item) => sourceKey(item.source_type)))).sort();
  return { values, labels: Object.fromEntries(values.map((value) => [value, sourceLabel(value)])) };
}

export function sourceMatches(item: Sourced, sourceType: string): boolean {
  return !sourceType || sourceKey(item.source_type) === sourceType;
}
