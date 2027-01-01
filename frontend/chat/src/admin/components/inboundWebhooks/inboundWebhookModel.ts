// Webhooks → Inbound: what the server returns and how it reads, in words. Pure: no React.
import { text, type Locale } from "../../../i18n/index";
import { providerFacts } from "../../../providers/installedFacts";

export type InboundEvent = {
  id: string;
  webhook_id: string;
  webhook_name?: string | null;
  source_type?: string | null;
  received_at: string | null;
  outcome: string;
  title: string;
  message: string;
  error: string;
  is_test: boolean;
  task_run_id: string | null;
  session_id: string | null;
};

export type InboundWebhook = {
  id: string;
  name: string;
  project_id: string;
  workspace_name: string;
  source_type: string;
  source_label: string;
  polled: boolean;
  is_active: boolean;
  has_secret: boolean;
  trigger_path: string;
  task_id: string | null;
  action: { id: string; name: string; workflow: string } | null;
  result_to: { kind: string; label: string; plugin_id?: string };
  state: "active" | "needs_setup" | "paused";
  setup_gap: string | null;
  setup_message: string;
  alert_filter: string;
  group_window_minutes: number;
  rate_limit_per_hour: number;
  week: { alerts: number; grouped: number; started: number };
  last_event: InboundEvent | null;
  /** Polled sources (source/source change) select their items with this query. */
  poll_query?: string;
  last_polled_at?: string | null;
  /** Review fix: calls without a signed timestamp are accepted only when this is set explicitly. */
  accept_untimestamped?: boolean;
  secret?: string;
};

export type InboundSource = {
  key: string;
  label: string;
  polled: boolean;
  samples: { key: string; label: string }[];
};

export type ActionOption = { id: string; name: string; project_id: string | null; config?: Record<string, unknown> };

export const OUTCOME_LABELS: Record<string, string> = {
  started: "Started",
  completed: "Analysis finished",
  failed: "Failed",
  grouped: "Grouped",
  skipped_resolved: "Skipped",
  skipped_filtered: "Skipped",
  skipped_rate_limit: "Skipped",
  needs_setup: "Waiting",
  rejected_signature: "Rejected",
  // backend inbound_alerts/call_guard.py: the same call again inside the replay window; nothing started.
  rejected_replay: "Duplicate",
};

const OUTCOME_LABELS_DE: Record<string, string> = {
  started: "Gestartet",
  completed: "Analyse abgeschlossen",
  failed: "Fehlgeschlagen",
  grouped: "Gruppiert",
  skipped_resolved: "Übersprungen",
  skipped_filtered: "Übersprungen",
  skipped_rate_limit: "Übersprungen",
  needs_setup: "Wartet",
  rejected_signature: "Abgelehnt",
  rejected_replay: "Duplikat",
};

/** An outcome in words; an outcome this page does not know yet reads as words, never as its code. */
export function outcomeLabel(outcome: string, locale: Locale = "en"): string {
  const known = OUTCOME_LABELS[outcome];
  if (known) return text(locale, known, OUTCOME_LABELS_DE[outcome] ?? known);
  const words = outcome.replace(/_/g, " ").trim();
  return words ? words.charAt(0).toUpperCase() + words.slice(1) : text(locale, "Call", "Aufruf");
}

/** Where the result goes; the run history is the server's fixed wording, a channel keeps its own name. */
export function resultLabel(webhook: InboundWebhook, locale: Locale = "en"): string {
  const { kind, label } = webhook.result_to;
  return kind === "run_history" ? text(locale, label, "Nur im Ausführungsverlauf") : label;
}

export type Tone = "ok" | "warn" | "error" | "muted";

export function outcomeTone(outcome: string): Tone {
  if (outcome === "completed" || outcome === "started") return "ok";
  if (outcome === "failed" || outcome === "rejected_signature") return "error";
  if (outcome === "needs_setup") return "warn";
  return "muted";
}

// The outcome's tone in the one state colour scale: a finished analysis is worth noticing, a started one is in
// progress, a refused call failed, a webhook that waits for setup needs a person; the rest is neutral.
type OutcomeStatusTone = "neutral" | "attention" | "problem" | "success" | "info";

const STATUS_TONES: Record<Tone, OutcomeStatusTone> = { ok: "neutral", warn: "attention", error: "problem", muted: "neutral" };

export function outcomeStatusTone(outcome: string): OutcomeStatusTone {
  if (outcome === "completed") return "success";
  if (outcome === "started") return "info";
  return STATUS_TONES[outcomeTone(outcome)];
}

export const FILTER_LABELS: Record<string, string> = {
  critical_warning: "Firing alerts with severity critical or warning",
  all_firing: "All firing alerts",
  all: "All calls, resolved ones too",
};

export const WORKFLOW_LABELS: Record<string, string> = {
  read_only: "read only",
  change: "may change things",
  deliver: "may deliver changes",
};

export function stateLine(webhook: InboundWebhook, locale: Locale = "en"): { text: string; tone: Tone } {
  if (webhook.state === "paused") {
    return { text: text(locale, "Paused · alerts are not accepted", "Pausiert · Alarme werden nicht angenommen"), tone: "muted" };
  }
  if (webhook.state === "needs_setup") {
    return { text: `${text(locale, "Needs setup", "Einrichtung nötig")} · ${webhook.setup_message}`, tone: "warn" };
  }
  if (!webhook.last_event) {
    return { text: text(locale, "Active · waiting for the first alert", "Aktiv · wartet auf den ersten Alarm"), tone: "ok" };
  }
  return { text: text(locale, "Active", "Aktiv"), tone: "ok" };
}

export function weekLine(webhook: InboundWebhook, locale: Locale = "en"): string {
  const { alerts, grouped } = webhook.week;
  if (!alerts) return text(locale, "No alerts this week", "Keine Alarme diese Woche");
  const base = text(locale, `${alerts} alert${alerts === 1 ? "" : "s"} this week`, `${alerts} Alarm${alerts === 1 ? "" : "e"} diese Woche`);
  return grouped ? base + text(locale, ` · ${grouped} grouped as repeats`, ` · ${grouped} als Wiederholung gruppiert`) : base;
}

export function triggerUrl(path: string, origin: string): string {
  return `${origin.replace(/\/$/, "")}${path}`;
}

export function groupLabel(minutes: number): string {
  if (!minutes) return "Start every time";
  if (minutes % 60 === 0) return `Group the same alert within ${minutes / 60} h`;
  return `Group the same alert within ${minutes} min`;
}

export function limitLabel(perHour: number): string {
  return `At most ${perHour} analyses per hour`;
}

/** Actions of this Workspace that can be started (agent turns); the server still checks the workflow. */
export function actionsForWorkspace(actions: ActionOption[], projectId: string): ActionOption[] {
  return actions.filter((action) => action.project_id === projectId);
}

/** The label of the query field of a polled source. */
export function pollQueryLabel(source: string): string {
  return providerFacts.find((facts) => facts.polledSource?.source === source)?.polledSource?.queryLabel ?? "Query";
}

export const NEW_ACTION = "__new_action__";

/** Tools that send a bearer token or sign only the body; their webhooks start with the explicit setting on. */
const CANNOT_SIGN_TIMESTAMP = new Set(["alertmanager", "grafana", "datadog", "pagerduty", "sentry", "scm_pull_request",
  "ci_build"]);
/** Sources the server always accepts without a timestamp: the code hosts send no timestamp header. */
const NEVER_SIGN_TIMESTAMP = new Set(["scm_pull_request", "ci_build"]);

export function cannotSignTimestamp(source: string): boolean {
  return CANNOT_SIGN_TIMESTAMP.has(source);
}

/** The code hosts of this build by name, or "Its senders" without one. */
function untimestampedHosts(): string {
  const names = providerFacts.flatMap((facts) => facts.untimestampedHost ?? [])
    .sort((a, b) => a.position - b.position).map((host) => host.name);
  if (names.length < 2) return "Its senders";
  return `${names.slice(0, -1).join(", ")} and ${names[names.length - 1]}`;
}

/** Why the setting cannot be turned off for this source, or "" when the person chooses. */
export function timestampFixedReason(source: string, senders = untimestampedHosts()): string {
  return NEVER_SIGN_TIMESTAMP.has(source)
    ? `${senders} send no timestamp header, so this stays on for this source.` : "";
}

/** Whether the server no longer lists a stored webhook's source: a record that cannot be started or tested. */
export function sourceIsGone(webhook: InboundWebhook, sources: InboundSource[]): boolean {
  return sources.length > 0 && !sources.some((source) => source.key === webhook.source_type);
}
