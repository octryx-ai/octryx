import type { BindingsOverview, KnowledgeBinding } from "../../../features/workspaceKnowledge/workspaceKnowledgeTypes";

export type BindingDirection = "reads_from" | "read_by";
export type BindingNote = { text: string; error: boolean };

export const EFFECTIVE_LABEL: Record<KnowledgeBinding["effective"], string> = {
  active: "active",
  inert: "inert: not read",
  revoked: "revoked",
};

const ABOVE_READER: Record<BindingDirection, string> = {
  reads_from: "the source's data classification is now above this Workspace's",
  read_by: "this Workspace's data classification is now above the reading Workspace's",
};

export function inertReason(binding: Pick<KnowledgeBinding, "inert_reason">, direction: BindingDirection): string {
  const code = binding.inert_reason;
  if (!code) return "the server gave no reason";
  if (code === "classification_above_reader") return ABOVE_READER[direction];
  if (code === "classification_unresolved") return "a Workspace has no data classification";
  if (code === "beyond_binding_limit") return "beyond the maximum number of bindings";
  return code.replace(/_/g, " ");
}

export const isClassificationReason = (binding: Pick<KnowledgeBinding, "inert_reason">) =>
  Boolean(binding.inert_reason?.startsWith("classification_"));

export function inertRemedy(binding: Pick<KnowledgeBinding, "inert_reason">): string {
  if (isClassificationReason(binding)) return "Check the data classification of both Workspaces.";
  if (binding.inert_reason === "beyond_binding_limit") return "Revoke a binding that is no longer needed.";
  return "Ask a platform operator to check it.";
}

export const ineffective = (rows: KnowledgeBinding[]) => rows.filter((binding) => binding.effective === "inert");

export function bindNote(overview: BindingsOverview, sourceId: string): BindingNote {
  const created = overview.reads_from.find((binding) => binding.workspace_id === sourceId && binding.state === "active");
  if (created?.effective === "inert") {
    return { error: true, text: `Bound, but not in effect: ${inertReason(created, "reads_from")}. Its knowledge is not read. ${inertRemedy(created)}` };
  }
  return { error: false, text: "Bound. Search, changes and code impact now read that Workspace too." };
}
