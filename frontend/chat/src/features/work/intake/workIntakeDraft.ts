import type { IntakeSelection } from "../../../providers/intakeTypes";
import { providerFacts } from "../../../providers/installedFacts";
import { pendingText, runAutomationText } from "../workIntakeRunsModel";
import type { IntakeSchedule } from "./workIntakeTypes";
import { REST_SOURCE, emptyRestForm, restFormOf } from "./restIntakeForm";
import { restBodyParts, restStepProblem } from "./restIntakeModel";
import type { RestDiscovery, RestSourceForm } from "./restIntakeForm";

export type FieldRole = { role: string; label: string; field: { id: string; name: string } | null };
export type DiscoveredStatus = { name: string; category?: string | null; state: string | null };

export type IntakeDiscovery = {
  source_type: string;
  work_states: Array<{ key: string; label: string }>;
  operation?: string;
  version?: string;
  projects?: Array<{ key: string; name: string }>;
  issue_types?: string[];
  statuses?: DiscoveredStatus[];
  fields?: FieldRole[] | { required: string[]; optional: string[] };
  tables?: string[];
  excluded_states?: string[];
  assignment_groups?: string[];
  services?: string[];
  reason?: string | null;
} & Omit<RestDiscovery, "fields">;

export type IntakeDraft = {
  id?: string;
  source_type: string;
  name: string;
  connection_id: string;
  is_active?: boolean;
  what: IntakeSelection;
  schedule: IntakeSchedule;
  how: {
    automation_mode: string;
    automation_labels: string[];
    automation_exclude_labels: string[];
    status_mapping: Record<string, string>;
    field_mapping: Record<string, string>;
    /** null follows the Workspace workflow; a missing key keeps the stored mode, so a new draft sends it only once touched. */
    sync_mode?: string | null;
  };
  rest?: RestSourceForm;
};

export const STEPS = ["Source", "What", "When", "How", "Preview"] as const;

export const SCHEDULE_CHOICES: Array<{ preset: string; label: string; hint: string }> = [
  { preset: "manual", label: "Manual only", hint: "Run from this page" },
  { preset: "every_15_min", label: "Every 15 min", hint: "Recommended for active projects" },
  { preset: "hourly", label: "Hourly", hint: "" },
  { preset: "every_4_hours", label: "Every 4 h", hint: "" },
  { preset: "daily_0600", label: "Daily 06:00", hint: "Workspace time zone" },
];

export const AUTOMATION_CHOICES: Array<{ mode: string; label: string; hint: string }> = [
  { mode: "needs_review", label: "Suggest only", hint: "Item lands in Intake; a person starts the work." },
  { mode: "direct", label: "Agent may start", hint: "Items with the automation label get a plan automatically." },
  { mode: "human_only", label: "Humans only", hint: "Track the item; the agent never acts on it." },
];

export const intakeRules = (kind: string) => providerFacts.find((pack) => pack.key === kind)?.intake;

export function newDraft(sourceType: string, connectionId: string, name = ""): IntakeDraft {
  const rules = intakeRules(sourceType);
  if (!rules) {
    return { source_type: sourceType, name, connection_id: connectionId, what: {}, schedule: { preset: "manual", cron: null },
      how: { automation_mode: "needs_review", automation_labels: [], automation_exclude_labels: [], status_mapping: {}, field_mapping: {} },
      ...(sourceType === REST_SOURCE ? { rest: emptyRestForm() } : {}) };
  }
  return {
    source_type: sourceType,
    name,
    connection_id: connectionId,
    what: rules.initial(),
    schedule: { preset: "every_15_min", cron: null },
    how: { automation_mode: "needs_review", automation_labels: ["octryx"], automation_exclude_labels: [],
      status_mapping: {}, field_mapping: {} },
  };
}

/** Defaults the discovery suggests, without overwriting what the draft already holds. */
export function withDiscovery(draft: IntakeDraft, found: IntakeDiscovery): IntakeDraft {
  const rules = intakeRules(draft.source_type);
  if (!rules || (found.source_type && found.source_type !== draft.source_type)) return draft;
  const status = { ...draft.how.status_mapping };
  for (const entry of found.statuses ?? []) if (!(entry.name in status) && entry.state) status[entry.name] = entry.state;
  const fields = { ...draft.how.field_mapping };
  if (!draft.id) for (const role of Array.isArray(found.fields) ? found.fields : []) if (role.field && !fields[role.role]) fields[role.role] = role.field.id;
  const what = !draft.id && rules.discover ? rules.discover(draft.what, found) : draft.what;
  return { ...draft, what, how: { ...draft.how, status_mapping: status, field_mapping: fields } };
}

export function toggled(values: string[], value: string): string[] {
  return values.includes(value) ? values.filter((entry) => entry !== value) : [...values, value];
}

export function editableDraft(draft: IntakeDraft): IntakeDraft {
  return draft.source_type === REST_SOURCE ? { ...draft, rest: restFormOf(draft.what, draft.how) } : draft;
}

export function stepProblem(step: number, draft: IntakeDraft, found: IntakeDiscovery | null = null): string | null {
  if (step === 0 && !draft.connection_id) return "Pick one of this Workspace's connections.";
  if (draft.source_type === REST_SOURCE && (step === 1 || step === 3)) {
    const form = draft.rest ?? emptyRestForm();
    return restStepProblem(step, form, found?.list_operations?.find((operation) => operation.op_key === form.operation));
  }
  if (step === 1) return intakeRules(draft.source_type)?.check(draft.what) ?? null;
  if (step === 2 && draft.schedule.preset === "custom" && !(draft.schedule.cron ?? "").trim()) {
    return "Enter the cron expression or pick a preset.";
  }
  return null;
}

export function intakeName(draft: IntakeDraft): string {
  if (draft.name.trim()) return draft.name.trim();
  if (draft.source_type === REST_SOURCE) return `REST ${draft.connection_id}${draft.rest?.operation ? ` · ${draft.rest.operation}` : ""}`;
  return intakeRules(draft.source_type)?.name(draft.what) ?? draft.connection_id;
}

export function draftPayload(draft: IntakeDraft): Record<string, unknown> {
  const { id: _id, is_active: _active, rest, ...payload } = draft;
  if (draft.source_type === REST_SOURCE) {
    return { source_type: draft.source_type, name: intakeName(draft), connection_id: draft.connection_id, schedule: draft.schedule,
      ...restBodyParts(rest ?? emptyRestForm(), draft.how) };
  }
  return { ...payload, name: intakeName(draft) };
}

export type PreviewFacts = {
  wouldImport: number | null;
  already: number | null;
  skipped: number | null;
  pending: string;
  automation: string;
  outside: string;
};

const num = (value: unknown) => (typeof value === "number" && Number.isFinite(value) ? value : null);

export function previewFacts(summary: Record<string, unknown>): PreviewFacts {
  const projected = "would_import" in summary;
  return {
    wouldImport: projected ? num(summary.would_import) : num(summary.imported),
    already: projected ? num(summary.already_in_work) : num(summary.updated),
    skipped: projected ? null : num(summary.skipped_closed),
    pending: pendingText(summary) || "0",
    automation: runAutomationText(summary),
    outside: summary.filtered_outside_allowlist === true ? "some, left out" : String(num(summary.dropped_out_of_scope) ?? 0),
  };
}
