import type { ConnectorDraft, ProjectConnectorAccess } from "../../providers/limitDraft";
export type { ConnectorDraft, ProjectConnectorAccess } from "../../providers/limitDraft";
import { limitKey, parseLimitField, productName, stringifyLimitField, unsupportedLimit } from "./projectConnectorLimitCodec";

export type ProjectConnectorAccessResponse = {
  project_id: string;
  connectors: ProjectConnectorAccess[];
};

export const EMPTY_DRAFT: ConnectorDraft = { enabled: false, genericLimits: {}, storedLimits: {} };

export function draftFromAccess(access: ProjectConnectorAccess): ConnectorDraft {
  const storedLimits = access.project_limits || {};
  const draft: ConnectorDraft = { enabled: access.project_enabled, storedLimits, genericLimits: {} };
  for (const field of access.limit_fields || []) {
    const value = stringifyLimitField(field, storedLimits[field]);
    const key = limitKey(field);
    if (key) draft[key] = value;
    else draft.genericLimits[field] = value;
  }
  return draft;
}

export function draftValueForField(draft: ConnectorDraft, field: string): string {
  const key = limitKey(field);
  return String((key ? draft[key] : draft.genericLimits[field]) ?? "");
}

export function buildLimits(draft: ConnectorDraft, limitFields: string[]): Record<string, unknown> {
  const limits: Record<string, unknown> = {};
  for (const field of limitFields) {
    const value = draftValueForField(draft, field);
    const stored = draft.storedLimits?.[field];
    // An unrelated edit must not change disabled entries or discard fields this build cannot represent.
    if (stored != null && (unsupportedLimit(field, stored) || value === stringifyLimitField(field, stored))) {
      limits[field] = stored;
      continue;
    }
    const parsed = parseLimitField(field, value, stored);
    if (parsed.length) limits[field] = parsed;
  }
  return limits;
}

export function hasAnyLimit(
  draft: ConnectorDraft,
  limitFields: string[],
): boolean {
  return Object.keys(buildLimits(draft, limitFields)).length > 0;
}

export function savedProjectLimitCount(access: ProjectConnectorAccess): number {
  return (access.limit_fields || []).filter((field) => {
    const value = access.project_limits?.[field];
    return Array.isArray(value) ? value.length > 0 : Boolean(value);
  }).length;
}

/** The saved Workspace limits in words (the connector table's Limits column). */
export function workspaceLimitText(count: number): string {
  if (!count) return "No Workspace limits";
  return `${count} Workspace limit${count === 1 ? "" : "s"}`;
}

export function inheritedSummary(access: ProjectConnectorAccess): string {
  const limits = access.effective_limits || {};
  const keys = Object.keys(limits);
  if (!keys.length) return "No platform limit is set.";
  return keys.map((key) => `${labelForLimitField(key)}: ${stringifyLimitField(key, limits[key]).split("\n").filter(Boolean).join(", ") || "none"}`).join("\n");
}

export function labelForLimitField(fieldName: string): string {
  const match = /^([a-z0-9]+)_allowed_(.+)$/.exec(fieldName);
  if (match) {
    const product = productName(match[1]) ?? match[1].charAt(0).toUpperCase() + match[1].slice(1);
    return `Allowed ${product} ${match[2].replace(/_/g, " ")}`;
  }
  const words = fieldName.split("_").filter(Boolean).map((word) => productName(word) ?? word);
  const text = words.join(" ");
  return text.charAt(0).toUpperCase() + text.slice(1);
}
