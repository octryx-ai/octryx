import { isNamedSource, isNativeSource, sourceAtStart, sourceBeforeNoun, sourceInText } from "./incident/workSourceModel";
import type { WorkItem } from "./workItemTypes";
import type { WorkStateEvent, WorkTransitionPreview, WorkWorkflowDefinition } from "../../features/work/workSyncWorkflowTypes";
import { workStateKey } from "./workBoardColumns";
import { SYNC_MODE_EXECUTE, syncModeOf } from "../../features/work/syncNames";

// The apply is bound to the previewed effects (effects_hash), so it writes exactly what the preview listed.

export function workflowsForItem(item: WorkItem, workflows: WorkWorkflowDefinition[]): WorkWorkflowDefinition[] {
  return workflows.filter(
    (workflow) => workflow.is_active && (!workflow.project_id || workflow.project_id === item.project_id),
  );
}

export function preselectedWorkflow(item: WorkItem, candidates: WorkWorkflowDefinition[]): WorkWorkflowDefinition | null {
  const own = candidates.filter((workflow) => workflow.project_id && workflow.project_id === item.project_id);
  const global = candidates.filter((workflow) => !workflow.project_id);
  return own.find((workflow) => workflow.is_default) ?? own[0] ?? global.find((workflow) => workflow.is_default) ?? global[0] ?? null;
}

export function targetStates(item: WorkItem, workflow: WorkWorkflowDefinition | null): { key: string; label: string }[] {
  if (!workflow) return [];
  const current = workStateKey(item.work_state);
  return (workflow.states || []).filter((state) => workStateKey(state.key) !== current);
}

export type SourceEffect = { kind: string; text: string };

function valueText(value: unknown): string {
  if (Array.isArray(value)) return value.map((entry) => String(entry)).join(", ");
  if (value === null || value === undefined) return "";
  return typeof value === "object" ? JSON.stringify(value) : String(value);
}

function effectText(kind: string, value: unknown): string {
  if (kind === "status") return `Status → ${valueText(value)}`;
  if (kind === "comment") return `Comment: ${valueText(value)}`;
  if (kind === "labels") return `Labels: ${valueText(value)}`;
  return `${kind}: ${valueText(value)}`;
}

const sentenceStart = (value: string) => value.charAt(0).toUpperCase() + value.slice(1);

export type TransitionPlan = {
  writesToSource: boolean;
  effects: SourceEffect[];
  localReason: string | null;
  conflict: string | null;
  blocked: string | null;
  offers: string[];
};

export function transitionPlan(
  item: WorkItem,
  workflow: WorkWorkflowDefinition | null,
  preview: WorkTransitionPreview,
): TransitionPlan {
  const sync = preview.source_sync_preview;
  const execute = syncModeOf(workflow?.sync_policy) === SYNC_MODE_EXECUTE;
  const source = sourceInText(item.source_type);
  const effects: SourceEffect[] = sync.effects.map((effect) => {
    const kind = String(effect?.kind || "");
    return { kind, text: kind === "status" ? statusEffectText(effect, sync, item.source_type) : effectText(kind, effect?.value) };
  });
  const writes = sync.will_mutate_source === true;
  let localReason: string | null = null;
  if (!writes) {
    localReason = isNativeSource(item.source_type)
      ? "This is a native work item, so only Octryx changes."
      : !execute
        ? `This workflow syncs to ${source} in dry-run mode only, so nothing is written to ${source}.`
        : !sync.sync_back
          ? `The target state has no ${sourceBeforeNoun(item.source_type)} sync-back, so nothing is written to ${source}.`
          : `The target state maps to nothing to write, so nothing is written to ${source}.`;
  }
  const conflict = preview.conflict?.has_conflict
    ? `${sentenceStart(source)} changed after this item was last synced${preview.conflict.reason ? ` (${preview.conflict.reason})` : ""}: run the intake sync first, then preview again.`
    : null;
  const offers = offeredTransitions(sync);
  const blocked = blockedText(sync, item.source_type);
  if (blocked) return { writesToSource: false, effects: [], localReason: null, conflict, blocked, offers };
  return { writesToSource: writes, effects: writes ? effects : [], localReason, conflict, blocked: null, offers };
}

type SourceType = string | null | undefined;

function outsideScope(sourceType: SourceType): string {
  const project = isNamedSource(sourceType) ? `${sourceInText(sourceType)} project` : "project";
  return `This item's ${project} is outside the Workspace's allowed ${project}s`;
}

export function blockedText(
  sync: WorkTransitionPreview["source_sync_preview"] | null | undefined, sourceType?: SourceType,
): string | null {
  const reason = typeof sync?.blocked_reason === "string" ? sync.blocked_reason.trim() : "";
  if (reason === "scope_not_allowed") {
    return `${outsideScope(sourceType)}, so applying would be refused and nothing would be written.`;
  }
  if (reason) return `Applying would be refused (${reason}), so nothing would be written.`;
  if (sync?.transition_available === false) {
    const mapped = (typeof sync.transition === "string" && sync.transition) || (typeof sync.target_status === "string" && sync.target_status) || "";
    return `${sourceAtStart(sourceType)} does not offer the mapped transition${mapped ? ` “${mapped}”` : ""} from the issue's current status, so applying would be refused before anything is written.`;
  }
  return null;
}

export function offeredTransitions(sync: WorkTransitionPreview["source_sync_preview"] | null | undefined): string[] {
  const entries = Array.isArray(sync?.offered_transitions) ? sync.offered_transitions : [];
  return entries.flatMap((entry) => {
    const name = typeof entry?.name === "string" ? entry.name.trim() : "";
    const to = typeof entry?.to === "string" ? entry.to.trim() : "";
    if (!name && !to) return [];
    if (!name) return [`→ ${to}`];
    return [to && to !== name ? `${name} → ${to}` : name];
  });
}

const INACTIVE_TEXT =
  "This workflow is deactivated, so it cannot move items. Choose an active workflow, or ask a Workspace admin to activate it.";
const scopeText = (sourceType: SourceType) =>
  `${outsideScope(sourceType)}, so nothing was written to ${sourceInText(sourceType)}.`;
const staleText = (sourceType: SourceType) =>
  `The workflow or what it writes to ${sourceInText(sourceType)} changed after the preview, so nothing was applied. Preview again to see what would be written now.`;

export function parseStringList(raw: string): string[] | null {
  const text = raw.trim();
  if (!text.startsWith("[") || !text.endsWith("]")) return null;
  const end = text.length - 1;
  const values: string[] = [];
  let index = 1;
  const skipSpace = () => {
    while (index < end && /\s/.test(text[index])) index += 1;
  };
  skipSpace();
  while (index < end) {
    const quote = text[index];
    if (quote !== "'" && quote !== '"') return null;
    index += 1;
    let value = "";
    while (index < end && text[index] !== quote) {
      if (text[index] === "\\" && index + 1 < end) {
        value += text[index + 1];
        index += 2;
      } else {
        value += text[index];
        index += 1;
      }
    }
    if (index >= end) return null;
    index += 1;
    values.push(value.trim());
    skipSpace();
    if (index === end) break;
    if (text[index] !== ",") return null;
    index += 1;
    skipSpace();
  }
  return values.filter(Boolean);
}

export type TransitionRefusal = { text: string; offers: string[] | null; stale: boolean };

export function transitionRefusal(error: unknown, sourceType?: SourceType): TransitionRefusal {
  const record = error && typeof error === "object" ? (error as { message?: unknown; code?: unknown }) : null;
  if (record?.code === "preview_stale") return { text: staleText(sourceType), offers: null, stale: true };
  if (record?.code === "workflow_inactive") return { text: INACTIVE_TEXT, offers: null, stale: true };
  if (record?.code === "scope_not_allowed") return { text: scopeText(sourceType), offers: null, stale: true };
  const text = typeof record?.message === "string" && record.message ? record.message : "The transition was not applied.";
  const match = /\S+ offers: (.*)$/.exec(text);
  if (!match) return { text, offers: null, stale: false };
  const list = match[1].trim();
  // An unreadable list is not guessed at: the server's text still says what the source offers.
  const offers = list === "none" ? [] : parseStringList(list);
  // The offers are shown once, as the list below the sentence.
  return { text: offers ? text.slice(0, match.index).trim() : text, offers, stale: false };
}

export function statusEffectText(
  effect: { value?: unknown; target_status?: unknown; transition?: unknown } | null | undefined,
  sync: WorkTransitionPreview["source_sync_preview"],
  sourceType?: SourceType,
): string {
  const named = (value: unknown) => (typeof value === "string" && value.trim() ? value.trim() : null);
  const target = named(effect?.target_status) ?? named(sync?.target_status);
  const transition = named(effect?.transition) ?? named(sync?.transition);
  if (target) return `Status → ${target}${transition ? ` (via the transition “${transition}”)` : ""}`;
  const value = named(effect?.value);
  if (transition && (!value || value === transition)) {
    return `Transition “${transition}” (${sourceInText(sourceType)} decides the resulting status)`;
  }
  return `Status → ${value ?? ""}`;
}

export function previewBinding(preview: WorkTransitionPreview | null): { effects_hash?: string; workflow_updated_at?: string } {
  if (!preview) return {};
  const sync = preview.source_sync_preview || {};
  const pick = (key: "effects_hash" | "workflow_updated_at") => {
    const value = sync[key];
    return typeof value === "string" && value ? value : null;
  };
  const hash = pick("effects_hash");
  const updated = pick("workflow_updated_at");
  return { ...(hash ? { effects_hash: hash } : {}), ...(updated ? { workflow_updated_at: updated } : {}) };
}

export function transitionResultText(
  toLabel: string,
  preview: WorkTransitionPreview | null | undefined,
  sourceType: string | null | undefined,
): string {
  const source = sourceInText(sourceType);
  const execution = (preview?.source_sync_preview?.execution || null) as Record<string, unknown> | null;
  if (!execution || execution.status === "no_driver") {
    return isNativeSource(sourceType) ? `Moved to ${toLabel}.` : `Moved to ${toLabel}. Nothing was written to ${source}.`;
  };
  const parts: string[] = [];
  if (execution.mode === "comment_only") parts.push("comment posted, status unchanged");
  else if (execution.transition_name || execution.resulting_status) {
    parts.push(`transition “${String(execution.transition_name || "")}” → ${String(execution.resulting_status || "")}`.trim());
    parts.push(execution.comment_posted ? "comment posted" : "no comment posted");
  }
  const labels = Array.isArray(execution.labels_applied) ? execution.labels_applied.map(String) : [];
  if (labels.length) parts.push(`labels applied: ${labels.join(", ")}`);
  // A label failure does not undo the transition.
  if (execution.labels_failed === true) parts.push("the labels could not be added");
  return `Moved to ${toLabel}. ${sentenceStart(source)}: ${parts.join("; ") || "updated"}.`;
}

/** What a state event wrote to the item's source; "" for a native item, which has none. */
export function sourceEffectText(event: WorkStateEvent, sourceType: string | null | undefined): string {
  if (isNativeSource(sourceType)) return "";
  return `${sentenceStart(sourceInText(sourceType))}: ${effectWords(event)}`;
}

function effectWords(event: WorkStateEvent): string {
  const execution = (event.source_sync_preview?.execution || null) as Record<string, unknown> | null;
  if (event.dry_run) return "nothing written (preview).";
  if (!execution || execution.status === "no_driver") return "nothing written.";
  if (execution.mode === "comment_only") return "comment posted, status unchanged.";
  const status = execution.resulting_status ? ` → ${String(execution.resulting_status)}` : "";
  const labels = Array.isArray(execution.labels_applied) ? execution.labels_applied.map(String).filter(Boolean) : [];
  const labelsFailed = execution.labels_failed === true ? ", the labels could not be added" : "";
  return `transition “${String(execution.transition_name || "")}”${status}${execution.comment_posted ? ", comment posted" : ""}${labels.length ? `, labels applied: ${labels.join(", ")}` : ""}${labelsFailed}.`;
}

export function workflowsHref(workspaceId: string | null | undefined): string {
  const query = new URLSearchParams({ area: "workflows", tab: "workflowList" });
  if (workspaceId) query.set("workspace_id", workspaceId);
  return `/chat?${query.toString()}`;
}
