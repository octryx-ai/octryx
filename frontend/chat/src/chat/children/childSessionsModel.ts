// The child sessions a thread started, as GET /api/v1/sessions/{id}/children answers them.

export const CHILDREN_POLL_MS = 10_000;

export type ChildSession = {
  sessionId: string;
  title: string;
  state: string;
  reason: string;
  readOnly: boolean;
  paths: string[];
  budgetUsd: string | null;
  spentUsd: string;
  report: string;
  reportWithheld: string;
};

const ACTIVE = new Set(["queued", "starting", "running"]);
const STATE_LABELS: Record<string, string> = {
  queued: "Waiting for a place",
  starting: "Starting",
  running: "Running",
  finished: "Finished",
  failed: "Failed",
  refused: "Not started",
  cancelled: "Cancelled",
  needs_configuration: "Needs configuration",
};

const text = (value: unknown): string => (typeof value === "string" ? value : "");

export function readChildren(answer: unknown): ChildSession[] {
  const rows = answer && typeof answer === "object" ? (answer as { children?: unknown }).children : null;
  if (!Array.isArray(rows)) return [];
  return rows.filter((row): row is Record<string, unknown> => Boolean(row) && typeof row === "object").map((row) => ({
    sessionId: text(row.session_id),
    title: text(row.title),
    state: text(row.state),
    reason: text(row.reason),
    readOnly: row.read_only === true,
    paths: Array.isArray(row.paths) ? row.paths.filter((path): path is string => typeof path === "string") : [],
    budgetUsd: text(row.budget_usd) || null,
    spentUsd: text(row.spent_usd) || "0",
    report: text(row.report),
    reportWithheld: text(row.report_withheld),
  }));
}

export function stateLabel(state: string): string {
  return STATE_LABELS[state] ?? state;
}

export function isActive(child: ChildSession): boolean {
  return ACTIVE.has(child.state);
}

export function costText(child: ChildSession): string {
  const spent = `${Number(child.spentUsd).toFixed(2)} USD`;
  return child.budgetUsd ? `${spent} of ${Number(child.budgetUsd).toFixed(2)} USD` : spent;
}

export function summaryText(children: ChildSession[]): string {
  const active = children.filter(isActive).length;
  return active ? `${active} of ${children.length} child sessions still running or waiting`
    : `${children.length} child ${children.length === 1 ? "session" : "sessions"}, all ended`;
}
