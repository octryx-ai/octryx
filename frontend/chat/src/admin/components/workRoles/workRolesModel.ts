// Presentation of work roles (board 8): badge texts, the role × function matrix, assignment rows, the
// members-without-role text and the error mapping (the audit words are in workRolesAudit). Pure, so unit tests cover it.
import { text as t, type Locale } from "../../../i18n/index";
import type { StatusTone } from "../../../layout/StatusLabel";
import type {
  Assignment,
  AssignmentSubject,
  CatalogTool,
  MemberRef,
  Risk,
  SubjectKind,
  ToolCatalog,
  ViaEntry,
  WorkFunction,
  WorkRole,
} from "./workRolesTypes";

export { auditChanges, auditSentence } from "./workRolesAudit";

export const TRUSTED_BADGE = "Trusted · no plan confirmation";
export const trustedBadge = (locale: Locale = "en") => t(locale, TRUSTED_BADGE, "Vertrauenswürdig · keine Planbestätigung");
export const NO_ROLE_TEXT =
  "You have no role in this Workspace, so no tools are available. A Workspace admin can assign one (Workspace › Roles).";
export const CONFLICT_TEXT = "Someone changed this meanwhile; reloaded.";
// Contract §6, in one line next to the command rule fields.
export const COMMAND_LAYERING_TEXT =
  "Checked on top of the Workspace's Command safety: its always-blocked commands still win. A deny here refuses, an " +
  "allow admits a command the strict shell would refuse; over all of a person's roles, deny wins over allow.";
export const commandLayeringText = (locale: Locale = "en") => t(locale, COMMAND_LAYERING_TEXT,
  "Wird zusätzlich zur Befehlssicherheit des Arbeitsbereichs geprüft: Immer gesperrte Befehle bleiben gesperrt. Ein Verbot hier " +
  "lehnt ab, eine Erlaubnis lässt einen Befehl zu, den die strenge Shell ablehnen würde; über alle Rollen einer Person geht Verbot vor Erlaubnis.");
// Built-in Workspace admin keeps these (409 role_keeps_function).
export const KEPT_FUNCTIONS: Record<string, string[]> = { workspace_admin: ["assign_roles", "workspace_settings"] };

export type Badge = { label: string; tone: StatusTone; title?: string };

export const originText = (builtIn: boolean, locale: Locale = "en") =>
  (builtIn ? t(locale, "Built-in", "Eingebaut") : t(locale, "Custom", "Eigene"));

/** The badges of a role, in the order they are shown: origin, trusted, inactive. */
export function roleBadges(role: Pick<WorkRole, "built_in" | "trusted" | "is_active">, locale: Locale = "en"): Badge[] {
  const badges: Badge[] = [{ label: originText(role.built_in, locale), tone: "neutral" }];
  if (role.trusted) {
    badges.push({ label: trustedBadge(locale), tone: "attention", title: t(locale, "Chat writes of its holders run without confirming a write plan.",
      "Schreibvorgänge aus dem Chat laufen für Personen mit dieser Rolle ohne Bestätigung eines Schreibplans.") });
  }
  if (!role.is_active) badges.push({ label: t(locale, "Inactive", "Inaktiv"), tone: "neutral" });
  return badges;
}

export type MatrixRow = { role: WorkRole; cells: boolean[]; muted: boolean };

// The seeds in the order a person reads them (contract §7, board 8): from "may chat" to "may change everything".
// The server lists by key; custom functions and roles follow the seeds, by name.
const FUNCTION_ORDER = ["read", "work_items", "delivery", "steer_runs", "approve_tools", "decide_as_po", "workspace_settings",
  "assign_roles", "global_settings"];
const ROLE_ORDER = ["workspace_admin", "product_manager", "engineer", "sre", "incident_lead", "support_agent", "agile_lead",
  "doc_owner", "viewer"];
const seedRank = (order: string[], key: string) => { const i = order.indexOf(key); return i < 0 ? order.length : i; };

/** Functions in reading order: the seeds first in their fixed order, then custom ones by name. */
export function orderFunctions<T extends Pick<WorkFunction, "key" | "name">>(functions: T[]): T[] {
  return [...functions].sort((a, b) =>
    seedRank(FUNCTION_ORDER, a.key) - seedRank(FUNCTION_ORDER, b.key) || a.name.localeCompare(b.name));
}

/** One row per role with one cell per function (in the functions' order); active roles first, built-in before custom. */
export function matrixRows(roles: WorkRole[], functions: WorkFunction[]): MatrixRow[] {
  const rank = (role: WorkRole) => (role.is_active ? 0 : 2) + (role.built_in ? 0 : 1);
  const columns = orderFunctions(functions);
  return [...roles]
    .sort((a, b) => rank(a) - rank(b) || seedRank(ROLE_ORDER, a.key) - seedRank(ROLE_ORDER, b.key) || a.name.localeCompare(b.name))
    .map((role) => ({
      role,
      cells: columns.map((fn) => role.function_keys.includes(fn.key)),
      muted: !role.is_active,
    }));
}

/** Function names for keys, in the given order; a key the catalog does not know stays as it is. */
export function functionNames(keys: string[], functions: Pick<WorkFunction, "key" | "name">[]): string[] {
  return keys.map((key) => functions.find((fn) => fn.key === key)?.name || key);
}

export function scopeText(workspaceId: string | null, workspaces: Array<{ id: string; name: string }>, locale: Locale = "en"): string {
  if (!workspaceId) return t(locale, "All Workspaces", "Alle Arbeitsbereiche");
  return `${t(locale, "Only", "Nur")} ${workspaces.find((ws) => ws.id === workspaceId)?.name || t(locale, "one Workspace", "ein Arbeitsbereich")}`;
}

const listNames = (names: string[], locale: Locale, max = 5) =>
  names.length <= max ? names.join(", ")
    : `${names.slice(0, max).join(", ")} ${t(locale, `and ${names.length - max} more`, `und ${names.length - max} weitere`)}`;

/** The line next to the "Role-based tools" switch, and the confirmation text before turning it on. */
export function membersWithoutRoleText(members: MemberRef[], enforced = false, locale: Locale = "en"): string {
  if (!members.length) return t(locale, "Every member has a role.", "Jedes Mitglied hat eine Rolle.");
  const n = members.length;
  const names = listNames(members.map((m) => m.label), locale);
  if (locale === "de") {
    const who = n === 1 ? "Dieses Mitglied" : `Diese ${n} Mitglieder`;
    const verb = enforced ? (n === 1 ? "hat keine Werkzeuge" : "haben keine Werkzeuge") : (n === 1 ? "wird keine Werkzeuge haben" : "werden keine Werkzeuge haben");
    return `${who} ${verb}: ${names}.`;
  }
  const verb = enforced ? (n === 1 ? "has" : "have") : "will have";
  return `${n === 1 ? "This member" : `These ${n} members`} ${verb} no tools: ${names}.`;
}

export function subjectKindLabel(subject: Pick<AssignmentSubject, "kind">, providerName?: string | null, locale: Locale = "en"): string {
  const base: Record<SubjectKind, string> = {
    user: "Person", group: t(locale, "Workspace group", "Arbeitsbereichsgruppe"), sso_group: t(locale, "SSO group", "SSO-Gruppe"),
    sso_role: t(locale, "SSO role", "SSO-Rolle"),
  };
  const label = base[subject.kind];
  return providerName && (subject.kind === "sso_group" || subject.kind === "sso_role") ? `${label} · ${providerName}` : label;
}

export function subjectKey(subject: AssignmentSubject): string {
  switch (subject.kind) {
    case "user": return `user:${subject.user_id}`;
    case "group": return `group:${subject.group_id}`;
    default: return `${subject.kind}:${subject.provider_id ?? "*"}:${subject.value}`;
  }
}

export function subjectLabel(subject: AssignmentSubject): string {
  if (subject.label) return subject.label;
  return subject.kind === "user" ? subject.user_id : subject.kind === "group" ? subject.group_id : subject.value;
}

export function membersText(subject: AssignmentSubject, members: number, locale: Locale = "en"): string {
  const people = `${members} ${members === 1 ? "person" : "people"}`;
  const shown = t(locale, people, `${members} ${members === 1 ? "Person" : "Personen"}`);
  return subject.kind === "sso_group" || subject.kind === "sso_role" ? `${shown} · ${t(locale, "from sign-in", "aus der Anmeldung")}` : shown;
}

export type AssignmentRow = {
  key: string;
  subject: AssignmentSubject;
  assignments: Assignment[];
  members: number;
};

/** Active assignments grouped by who they reach: one row per subject with all its roles. */
export function assignmentRows(assignments: Assignment[]): AssignmentRow[] {
  const order: SubjectKind[] = ["sso_group", "sso_role", "group", "user"];
  const rows = new Map<string, AssignmentRow>();
  for (const assignment of assignments) {
    if (!assignment.is_active) continue;
    const key = subjectKey(assignment.subject);
    const row = rows.get(key) ?? { key, subject: assignment.subject, assignments: [], members: 0 };
    row.assignments.push(assignment);
    row.members = Math.max(row.members, assignment.members);
    rows.set(key, row);
  }
  return [...rows.values()].sort((a, b) =>
    order.indexOf(a.subject.kind) - order.indexOf(b.subject.kind) || subjectLabel(a.subject).localeCompare(subjectLabel(b.subject)));
}

/** How a role reaches a person ("directly", "via SSO group eng-developers"). */
export function viaText(via: ViaEntry, locale: Locale = "en"): string {
  if (via.kind === "user") return t(locale, "directly", "direkt");
  const name = via.label || via.value || "";
  return `${t(locale, "via", "über")} ${subjectKindLabel({ kind: via.kind }, null, locale)} ${name}`.trim();
}

export function writeConnectionsText(value: "all" | string[], connections: Array<{ id: string; name: string }>, locale: Locale = "en"): string {
  if (value === "all") return t(locale, "All connections", "Alle Verbindungen");
  if (!value.length) return t(locale, "No connection", "Keine Verbindung");
  return value.map((id) => connections.find((c) => c.id === id)?.name || t(locale, "Unknown connection", "Unbekannte Verbindung")).join(", ");
}

// ---- Errors ---------------------------------------------------------------------------------------------------------

export type ErrorView = { message: string; setting: string | null; whoCanChange: string | null; conflict: boolean };

/** What a failed call shows: the API's message plus `setting` / `who_can_change` verbatim; a version conflict says so. */
export function errorView(error: unknown, fallback?: string, locale: Locale = "en"): ErrorView {
  const err = (error ?? {}) as { code?: string | null; message?: string; detail?: Record<string, unknown> };
  const detail = err.detail ?? {};
  const code = err.code ?? (typeof detail.code === "string" ? detail.code : null);
  const str = (value: unknown) => (typeof value === "string" && value.trim() ? value : null);
  if (code === "version_conflict") {
    return { message: t(locale, CONFLICT_TEXT, "Jemand hat dies inzwischen geändert; neu geladen."), setting: null, whoCanChange: null, conflict: true };
  }
  return {
    message: str(detail.message) ?? str(err.message) ?? fallback
      ?? t(locale, "The change could not be saved.", "Die Änderung konnte nicht gespeichert werden."),
    setting: str(detail.setting),
    whoCanChange: str(detail.who_can_change),
    conflict: false,
  };
}

/** A refusal in one line: the server's message, the setting it names and who can change it. */
export function refusalLine(view: ErrorView, locale: Locale = "en"): string {
  return [
    view.message,
    view.setting && `${t(locale, "Setting", "Einstellung")}: ${view.setting}`,
    view.whoCanChange && `${t(locale, "Who can change it", "Wer es ändern kann")}: ${view.whoCanChange}`,
  ].filter(Boolean).join(" ");
}

// ---- Tool sets ------------------------------------------------------------------------------------------------------

export const RISK_LABEL: Record<Risk, string> = { read: "Read", write: "Write", admin: "Admin" };
const RISK_LABEL_DE: Record<Risk, string> = { read: "Lesen", write: "Schreiben", admin: "Admin" };
export const riskLabel = (risk: Risk, locale: Locale = "en") => t(locale, RISK_LABEL[risk], RISK_LABEL_DE[risk]);
export const RISKS: Risk[] = ["read", "write", "admin"];

export type ToolGroupView = { key: string; label: string; risks: Array<{ risk: Risk; tools: CatalogTool[] }> };

/** The catalog grouped by connector, then risk; empty risks are left out. */
export function toolGroups(catalog: ToolCatalog): ToolGroupView[] {
  return catalog.groups
    .map((group) => ({
      key: group.connector ?? "platform",
      label: group.label,
      risks: RISKS.map((risk) => ({ risk, tools: group.risks[risk] ?? [] })).filter((entry) => entry.tools.length > 0),
    }))
    .filter((group) => group.risks.length > 0);
}

/** Entries that are not a catalog tool and not an offered selector: globs and selectors the user added. */
export function extraEntries(entries: string[], catalog: ToolCatalog): string[] {
  const known = new Set<string>([
    ...catalog.groups.flatMap((group) => RISKS.flatMap((risk) => (group.risks[risk] ?? []).map((tool) => tool.name))),
    ...catalog.selectors.map((selector) => selector.entry),
  ]);
  return entries.filter((entry) => !known.has(entry));
}

export function toggleEntry(entries: string[], entry: string, on: boolean): string[] {
  const without = entries.filter((item) => item !== entry);
  return on ? [...without, entry] : without;
}

export function unknownEntriesText(unknown: string[], locale: Locale = "en"): string | null {
  if (!unknown.length) return null;
  const n = unknown.length;
  const names = listNames(unknown, locale, 8);
  return t(locale,
    `${n === 1 ? "1 entry matches" : `${n} entries match`} no tool today: ${names}. ` +
      `${n === 1 ? "It is" : "They are"} kept, because a tool may arrive later.`,
    `${n === 1 ? "1 Eintrag passt" : `${n} Einträge passen`} heute zu keinem Werkzeug: ${names}. ` +
      `${n === 1 ? "Er bleibt" : "Sie bleiben"} erhalten, weil ein Werkzeug später dazukommen kann.`);
}
