import { triageFlows } from "../../../providers/workSources";
import { text, type Locale } from "../../../i18n/index";

export const TRIAGE_ROUTING_PATH = "/api/v1/workflow-runs/triage-routing";
export const NO_FOLLOW_UP = "";

export type RouteRow = { type: string; workflowKey: string };
export type TriageRouting = { rows: RouteRow[]; defaults: Record<string, string>; canEdit: boolean };

const TYPE = /^[a-z][a-z0-9_-]{0,39}$/;
const isRecord = (value: unknown): value is Record<string, unknown> =>
  typeof value === "object" && value !== null && !Array.isArray(value);

export const triageRoutingPath = (projectId: string) =>
  `${TRIAGE_ROUTING_PATH}?project_id=${encodeURIComponent(projectId)}`;

export function readTriageRouting(payload: unknown): TriageRouting | null {
  if (!isRecord(payload) || !isRecord(payload.effective) || !isRecord(payload.defaults)) return null;
  const defaults = Object.fromEntries(Object.entries(payload.defaults)
    .filter((entry): entry is [string, string] => typeof entry[1] === "string"));
  const rows = Object.entries(payload.effective).map(([type, key]) => ({
    type,
    workflowKey: typeof key === "string" ? key : NO_FOLLOW_UP,
  }));
  return { rows, defaults, canEdit: payload.can_edit === true };
}

export function triageRoutingError(rows: RouteRow[], locale: Locale = "en"): string | null {
  const types = rows.map((row) => row.type.trim().toLowerCase());
  if (types.some((type) => !TYPE.test(type))) {
    return text(locale, "Name each type in lower case (letters, digits, - or _).", "Schreibe jeden Typ klein (Buchstaben, Ziffern, - oder _).");
  }
  if (new Set(types).size !== types.length) return text(locale, "Each type appears once.", "Jeder Typ kommt nur einmal vor.");
  if (rows.some((row) => triageFlows.includes(row.workflowKey))) {
    return text(locale, "A type never routes back to the triage.", "Ein Typ führt nie zurück zur Triage.");
  }
  return null;
}

/** The types with a default route that the rows no longer name: saving switches their follow-up off. */
export function switchedOffTypes(rows: RouteRow[], defaults: Record<string, string>): string[] {
  return Object.keys(defaults).filter((type) => !rows.some((row) => row.type.trim().toLowerCase() === type));
}

// PUT replaces the Workspace layer, so only what differs from the defaults is sent.
export function triageRoutingPayload(rows: RouteRow[], defaults: Record<string, string>): { routes: Record<string, string | null> } {
  const routes: Record<string, string | null> = {};
  for (const row of rows) {
    const type = row.type.trim().toLowerCase();
    const key = row.workflowKey.trim() || null;
    if (defaults[type] !== undefined && defaults[type] === key) continue;
    routes[type] = key;
  }
  for (const type of switchedOffTypes(rows, defaults)) routes[type] = null;
  return { routes };
}
