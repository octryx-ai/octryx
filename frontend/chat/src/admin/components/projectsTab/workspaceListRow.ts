import { text, type Locale } from "../../../i18n/index";
import type { AdminProjectQuality } from "../../types/projectQualityTypes";

export const WORKSPACE_LIST_COLUMN_LABELS = {
  workspace: "Name",
  class: "Class",
  members: "Members",
  problems: "Problems",
  updated: "Updated",
  actions: "Actions",
} as const;

export const CLASS_LABELS: Record<string, string> = {
  public: "Public",
  internal: "Internal",
  confidential: "Confidential",
  restricted: "Restricted",
  secret: "Secret",
};

const CLASS_LABELS_DE: Record<string, string> = {
  public: "Öffentlich",
  internal: "Intern",
  confidential: "Vertraulich",
  restricted: "Eingeschränkt",
  secret: "Geheim",
};

const BADGE_LABELS_DE: Record<string, string> = { default: "Standard", system: "System", template: "Vorlage" };

/** A row badge ("default", "system", "template") as a label. */
export function workspaceBadgeLabel(badge: string, locale: Locale = "en"): string {
  const label = badge.charAt(0).toUpperCase() + badge.slice(1);
  return text(locale, label, BADGE_LABELS_DE[badge] ?? label);
}

export type WorkspaceListRow = {
  id: string;
  name: string;
  badges: string[];
  description: string;
  descriptionTitle: string;
  isActive: boolean;
  statusLabel: "Active" | "Inactive";
  classLabel: string;
  members: number | null;
  updatedAt: string | null;
};

type WorkspaceRowSource = Pick<AdminProjectQuality, "id" | "name" | "description" | "is_active"> &
  Partial<Pick<AdminProjectQuality, "is_system" | "is_default" | "template_key">> & {
    class?: unknown;
    workspace_class?: unknown;
    member_count?: unknown;
    members_count?: unknown;
    updated_at?: unknown;
  };

export function classLabelOf(level: string, locale: Locale = "en"): string {
  const label = CLASS_LABELS[level] ?? level.replace(/^./, (char) => char.toUpperCase());
  return text(locale, label, CLASS_LABELS_DE[level] ?? label);
}

function classOf(project: WorkspaceRowSource, locale: Locale): string {
  const raw = typeof project.class === "string" ? project.class : typeof project.workspace_class === "string" ? project.workspace_class : "";
  return raw ? classLabelOf(raw, locale) : "—";
}

export type WorkspaceClasses = Record<string, { level: string | null; source: string }>;

export function readWorkspaceClasses(payload: unknown): WorkspaceClasses {
  const rows = payload && typeof payload === "object" ? (payload as { workspaces?: unknown }).workspaces : null;
  const classes: WorkspaceClasses = {};
  for (const item of Array.isArray(rows) ? rows : []) {
    if (!item || typeof item !== "object" || typeof item.id !== "string") continue;
    classes[item.id] = { level: typeof item.level === "string" && item.level ? item.level : null,
      source: typeof item.source === "string" ? item.source : "" };
  }
  return classes;
}

export type WorkspaceClassCell = { label: string; title: string; action: "set" | "show" | null };

export function workspaceClassCell(row: Pick<WorkspaceListRow, "id" | "classLabel" | "isActive">,
  classes: WorkspaceClasses | null, locale: Locale = "en"): WorkspaceClassCell {
  const known = classes?.[row.id];
  if (known?.level) {
    return { label: classLabelOf(known.level, locale), action: null,
      title: known.source === "instance_default" ? text(locale, "From the instance default", "Aus der Vorgabe der Installation") : "" };
  }
  if (row.classLabel !== "—") return { label: row.classLabel, title: "", action: null };
  if (known || (classes && row.isActive)) {
    return { label: text(locale, "Not set", "Nicht festgelegt"), action: "set",
      title: text(locale, "This Workspace has no data classification yet.", "Dieser Arbeitsbereich hat noch keine Datenklassifizierung.") };
  }
  return { label: "", title: "", action: "show" };
}

function countOf(value: unknown): number | null {
  return typeof value === "number" && Number.isFinite(value) && value >= 0 ? value : null;
}

export function workspaceListRow(project: WorkspaceRowSource, locale: Locale = "en"): WorkspaceListRow {
  const rawDescription = String(project.description || "");
  const badges: string[] = [];
  if (project.is_default) badges.push("default");
  if (project.is_system) badges.push("system");
  if (project.template_key) badges.push("template");
  return {
    id: project.id,
    name: project.name,
    badges,
    description: rawDescription.replace(/\s+/g, " ").trim(),
    descriptionTitle: rawDescription.trim(),
    isActive: Boolean(project.is_active),
    statusLabel: project.is_active ? "Active" : "Inactive",
    classLabel: classOf(project, locale),
    members: countOf(project.member_count) ?? countOf(project.members_count),
    updatedAt: typeof project.updated_at === "string" && project.updated_at ? project.updated_at : null,
  };
}

export function problemCountsByWorkspace(
  problems: ReadonlyArray<{ severity: string; workspace: { id: string } | null }>,
): Record<string, { total: number; problem: number }> {
  const counts: Record<string, { total: number; problem: number }> = {};
  for (const item of problems) {
    const id = item.workspace?.id;
    if (!id) continue;
    const entry = (counts[id] ||= { total: 0, problem: 0 });
    entry.total += 1;
    if (item.severity === "problem") entry.problem += 1;
  }
  return counts;
}
