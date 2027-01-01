import type { IntakeSelection, WorkIntakeRules } from "../intakeTypes";

const list = (value: string[] | boolean | string | null | undefined) => (Array.isArray(value) ? value : []);

/** The JQL a run sends: the connection's projects always wrap the custom JQL. */
export function jqlPreview(what: IntakeSelection): string {
  const projects = list(what.project_keys);
  const custom = typeof what.jql === "string" ? what.jql.trim() : "";
  const clause = projects.length ? `project in (${projects.join(", ")})` : "project in (the connection's projects)";
  return custom ? `${clause} AND (${custom})` : clause;
}

export const intake: WorkIntakeRules = {
  label: "Jira",
  initial: () => ({ project_keys: [] }),
  name: (what) => `Jira ${list(what.project_keys).join(", ")}`.trim(),
  check: (what) => list(what.project_keys).length ? null : "Pick at least one project.",
  canCount: (what) => list(what.project_keys).length > 0,
  describe(what, t) {
    const parts: string[] = [];
    const projects = list(what.project_keys);
    parts.push(projects.length ? `${t("Project", "Projekt")} ${projects.join(", ")}` : t("All allowed projects", "Alle erlaubten Projekte"));
    if (list(what.issue_types).length) parts.push(list(what.issue_types).join(", "));
    if (list(what.labels_include).length) parts.push(`${t("label", "Label")} ${list(what.labels_include).join(", ")}`);
    if (list(what.labels_exclude).length) parts.push(`${t("without", "ohne")} ${list(what.labels_exclude).join(", ")}`);
    return parts;
  },
};
