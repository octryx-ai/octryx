import type { AdminConnector } from "../../../features/governance/adminPanelTypes.usersProviders";
import { text as t, type Locale } from "../../../i18n/index";

// Mirrors backend servicenow_record_limit.py; the string draft keeps each list as a JSON array.

export const GROUPS_FIELD = "servicenow_assignment_groups";
export const SERVICES_FIELD = "servicenow_services";
export const MODE_FIELD = "servicenow_filter_mode";
export const LIMIT_FIELDS = [GROUPS_FIELD, SERVICES_FIELD, MODE_FIELD] as const;
export const FILTER_MODES = ["all", "any"] as const;
export type FilterMode = (typeof FILTER_MODES)[number];
export const MAX_GROUPS = 50;
export const MAX_GROUP_CHARS = 100;

export type LimitNoun = "group" | "service";

export function limitHelp(noun: LimitNoun, locale: Locale = "en"): string {
  return noun === "group"
    ? t(locale, "Only incidents, changes and records of these assignment groups are read (chat, Knowledge MCP, source sync, intake). Names or sys_ids. Empty: no limit.",
      "Gelesen werden nur Incidents, Changes und Datensätze dieser Zuweisungsgruppen (Chat, Knowledge MCP, Quellensynchronisierung, Intake). Namen oder sys_ids. Leer: keine Einschränkung.")
    : t(locale, "Only records of these services are read (Table API: business_service; Scripted REST: service). Names or sys_ids. Empty: no limit.",
      "Gelesen werden nur Datensätze dieser Services (Table API: business_service; Scripted REST: service). Namen oder sys_ids. Leer: keine Einschränkung.");
}

export function modeHelp(mode: FilterMode, locale: Locale = "en"): string {
  return mode === "all"
    ? t(locale, "Both must match: a record of one of the groups AND one of the services.",
      "Beides muss zutreffen: ein Datensatz einer der Gruppen UND eines der Services.")
    : t(locale, "Either may match: a record of one of the groups OR one of the services (never one outside both lists).",
      "Eines genügt: ein Datensatz einer der Gruppen ODER eines der Services (nie einer ausserhalb beider Listen).");
}

export type KnownValue = { name: string; count: number };
export type KnownValues = { groups: KnownValue[]; services: KnownValue[]; scanned: number };

// eslint-disable-next-line no-control-regex
const FORBIDDEN = /[\^,\u0000-\u001f\u007f]|javascript:/i;

const textList = (value: unknown): string[] =>
  Array.isArray(value) ? value.filter((entry): entry is string => typeof entry === "string" && entry.trim() !== "").map((entry) => entry.trim()) : [];

export function normalizeGroup(value: string): string {
  return value.split(/\s+/).filter(Boolean).join(" ");
}

export function groupEntryProblem(entry: string, current: readonly string[], noun: LimitNoun = "group", locale: Locale = "en"): string | null {
  const group = normalizeGroup(entry);
  if (!group) return t(locale, `Enter a ${noun} name or sys_id.`, "Geben Sie einen Namen oder eine sys_id ein.");
  if (entry.trim().length > MAX_GROUP_CHARS) {
    return t(locale, `A ${noun} has at most ${MAX_GROUP_CHARS} characters.`, `Ein Eintrag hat höchstens ${MAX_GROUP_CHARS} Zeichen.`);
  }
  if (FORBIDDEN.test(group)) {
    return t(locale, `A ${noun} must not contain ^, a comma, control characters or "javascript:".`,
      "Ein Eintrag darf weder ^, Kommas, Steuerzeichen noch „javascript:“ enthalten.");
  }
  if (current.some((existing) => existing.toLowerCase() === group.toLowerCase())) {
    return t(locale, `This ${noun} is already in the list.`, "Dieser Eintrag ist bereits in der Liste.");
  }
  if (current.length >= MAX_GROUPS) return t(locale, `At most ${MAX_GROUPS} ${noun}s.`, `Höchstens ${MAX_GROUPS} Einträge.`);
  return null;
}

export function addGroup(
  current: readonly string[], entry: string, noun: LimitNoun = "group", locale: Locale = "en",
): { groups: string[]; problem: string | null } {
  const problem = groupEntryProblem(entry, current, noun, locale);
  return problem ? { groups: [...current], problem } : { groups: [...current, normalizeGroup(entry)], problem: null };
}

export function removeGroup(current: readonly string[], index: number): string[] {
  return current.filter((_, at) => at !== index);
}

export function storedGroups(connector: Pick<AdminConnector, "public_fields">, field: string = GROUPS_FIELD): string[] {
  return textList(connector.public_fields?.[field]);
}

export function draftGroups(connector: Pick<AdminConnector, "public_fields">, draft: Record<string, string>, field: string = GROUPS_FIELD): string[] {
  const value = draft[field];
  if (value === undefined || value.trim() === "") return value === undefined ? storedGroups(connector, field) : [];
  try {
    return textList(JSON.parse(value));
  } catch {
    return storedGroups(connector, field);
  }
}

export const groupsDraftValue = (groups: readonly string[]) => JSON.stringify(groups);

export function storedMode(connector: Pick<AdminConnector, "public_fields">): FilterMode {
  return connector.public_fields?.[MODE_FIELD] === "any" ? "any" : "all";
}

export function draftMode(connector: Pick<AdminConnector, "public_fields">, draft: Record<string, string>): FilterMode {
  const value = draft[MODE_FIELD];
  return value === "any" || value === "all" ? value : storedMode(connector);
}

function listSaveFields(connector: AdminConnector, draft: Record<string, string>, field: string): Record<string, unknown> {
  if (draft[field] === undefined) return {};
  const groups = draftGroups(connector, draft, field);
  if (groups.length) return { [field]: groups };
  return storedGroups(connector, field).length ? { [field]: [] } : {};
}

// [] clears stored entries; an empty list with nothing stored is omitted so an untouched save changes nothing.
export function serviceNowGroupsSaveFields(connector: AdminConnector, draft: Record<string, string>): Record<string, unknown> {
  const mode = draft[MODE_FIELD];
  return {
    ...listSaveFields(connector, draft, GROUPS_FIELD),
    ...listSaveFields(connector, draft, SERVICES_FIELD),
    ...((mode === "all" || mode === "any") && mode !== storedMode(connector) ? { [MODE_FIELD]: mode } : {}),
  };
}

export function limitSummary(
  groups: readonly string[], services: readonly string[], mode: FilterMode, locale: Locale = "en",
): string | null {
  const groupNames = groups.join(", ");
  const serviceNames = services.join(", ");
  if (!groups.length && !services.length) return null;
  if (!groups.length) return t(locale, `Only the services ${serviceNames}.`, `Nur die Services ${serviceNames}.`);
  if (!services.length) return t(locale, `Only the assignment groups ${groupNames}.`, `Nur die Zuweisungsgruppen ${groupNames}.`);
  return t(locale, `Only the assignment groups ${groupNames} ${mode === "any" ? "or" : "and"} the services ${serviceNames}.`,
    `Nur die Zuweisungsgruppen ${groupNames} ${mode === "any" ? "oder" : "und"} die Services ${serviceNames}.`);
}

const knownList = (value: unknown): KnownValue[] =>
  (Array.isArray(value) ? value : [])
    .filter((entry): entry is Record<string, unknown> => typeof entry === "object" && entry !== null)
    .map((entry) => ({ name: typeof entry.name === "string" ? entry.name.trim() : "", count: typeof entry.count === "number" ? entry.count : 0 }))
    .filter((entry) => entry.name !== "");

export function readKnownValues(payload: unknown): KnownValues | null {
  if (typeof payload !== "object" || payload === null) return null;
  const record = payload as Record<string, unknown>;
  if (!Array.isArray(record.assignment_groups) && !Array.isArray(record.services)) return null;
  return {
    groups: knownList(record.assignment_groups),
    services: knownList(record.services),
    scanned: typeof record.scanned === "number" ? record.scanned : 0,
  };
}

export function suggestionsFor(known: readonly KnownValue[], current: readonly string[]): KnownValue[] {
  const taken = new Set(current.map((entry) => normalizeGroup(entry).toLowerCase()));
  return known.filter((entry) => !taken.has(normalizeGroup(entry.name).toLowerCase()));
}
