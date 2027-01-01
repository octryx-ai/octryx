// What each source's last sync reported about access. Counts and fixed reason codes only: no item id or title leaves here.
import { apiTimeOf } from "../apiTime";
import { completedWithFailures, runFailures, runPageCounts, withheldReasons } from "../connectorFreshness";
import type { RunReport, SourceConnector } from "../connectorTypes";
import { isLocalSnapshot } from "../gitRepositoryScope";
import { aclStateOf } from "../rest/restSourceSample";
import { lastSyncAt } from "../sources/sourceState";

export type AccessFinding = "unresolved" | "withheld" | "incomplete" | "unreported";
export const ACCESS_FINDINGS: AccessFinding[] = ["unresolved", "withheld", "incomplete", "unreported"];

/** A reported count; `atLeast` when more may exist. Null means the server did not report it, which is never zero. */
export type AccessCount = { value: number; atLeast: boolean } | null;
export type IncompleteCause = "failed" | "open" | "items";

export type ConnectorAccess = {
  connector: SourceConnector;
  findings: AccessFinding[];
  withheld: AccessCount;
  unresolved: AccessCount;
  served: number | null;
  // Whether the Workspace enforces source permissions; null when not reported.
  enforced: boolean | null;
  incomplete: IncompleteCause | null;
  // The server's fixed code for a run that failed, never free text about an item.
  reason: string | null;
  neverSynced: boolean;
  snapshot: boolean;
  lastSyncAt: number | null;
};

const isCount = (value: unknown): value is number => typeof value === "number" && Number.isFinite(value) && value >= 0;
const isMap = (value: unknown) => Boolean(value) && typeof value === "object" && !Array.isArray(value);
const hasReasons = (report: RunReport) => isMap(report.withheld_reasons) || isMap(report.skipped_reasons);

function incompleteCause(connector: SourceConnector): IncompleteCause | null {
  const { last_run: run, cursor } = connector;
  if (run?.state === "failed" || run?.state === "needs_configuration") return "failed";
  if (cursor?.pass_started_at || run?.state === "running" || run?.state === "budget_exhausted"
    || run?.report?.pass_completed === false || run?.report?.repository?.partial) return "open";
  if (completedWithFailures(run)) return "items";
  const closed = apiTimeOf(cursor?.last_pass_closed_at);
  const uncounted = !run && closed !== null && (cursor?.last_pass_failures ?? 0) > 0
    && closed > (apiTimeOf(cursor?.last_completed_at) ?? 0);
  return uncounted ? "items" : null;
}

// The two reasons a listing can give for the same item: a run's skip reasons and its withheld reasons.
function reportedUnresolved(report: RunReport): number {
  return Math.max(withheldReasons(report).unresolved, withheldReasons({ skipped_reasons: report.skipped_reasons }).unresolved);
}

function withheldCount(report: RunReport | null | undefined, open: boolean): AccessCount {
  if (!report) return null;
  if (isCount(report.withheld)) {
    // The dedicated total covers both reasons, so items with unresolved permissions are not counted twice.
    return { value: Math.max(0, runPageCounts(report).withheld - reportedUnresolved(report)), atLeast: open };
  }
  if (hasReasons(report)) return { value: withheldReasons(report).restricted, atLeast: open };
  return report.skipped === 0 ? { value: 0, atLeast: open } : null;
}

function unresolvedCount(connector: SourceConnector, open: boolean): AccessCount {
  const run = connector.last_run;
  if (!run?.report) return null;
  const { report } = run;
  const { failed, deferred } = runFailures(report);
  const explained = (run.outcomes ?? []).filter((item) => (item.outcome === "failed" || item.outcome === "deferred") && item.reason).length;
  const listed = (run.outcomes ?? []).filter((item) => item.reason === "acl_unresolved").length;
  const known = Math.max(reportedUnresolved(report), listed);
  // The per-item log is capped, so a failure without a reason may be a permission failure too.
  const unexplained = failed + deferred > Math.max(explained, known);
  if (known > 0) return { value: known, atLeast: open || unexplained };
  if (unexplained) return null;
  return hasReasons(report) || report.skipped === 0 || explained > 0 ? { value: 0, atLeast: open } : null;
}

export function connectorAccess(connector: SourceConnector): ConnectorAccess {
  const { last_run: run, cursor } = connector;
  const incomplete = incompleteCause(connector);
  const withheld = withheldCount(run?.report, incomplete !== null);
  const unresolved = unresolvedCount(connector, incomplete !== null);
  const heldBack = withheld === null && aclStateOf(connector.acl)?.restricted_items_withheld === true;
  const enforced = run?.report?.acl_enforced ?? connector.acl?.acl_enforced;
  const found: Record<AccessFinding, boolean> = {
    unresolved: (unresolved?.value ?? 0) > 0,
    withheld: heldBack || (withheld?.value ?? 0) > 0,
    incomplete: incomplete !== null,
    unreported: withheld === null || unresolved === null,
  };
  return {
    connector, withheld, unresolved, incomplete,
    findings: ACCESS_FINDINGS.filter((finding) => found[finding]),
    served: isCount(connector.served_items) ? connector.served_items : null,
    enforced: typeof enforced === "boolean" ? enforced : null,
    reason: incomplete === "failed" ? run?.reason ?? null : null,
    neverSynced: !run && !cursor?.completed_passes && !cursor?.pass_started_at && lastSyncAt(connector) === null,
    snapshot: isLocalSnapshot(connector),
    lastSyncAt: lastSyncAt(connector),
  };
}

export type AccessSummary = {
  sources: number;
  affected: number;
  counts: Record<AccessFinding, number>;
  withheld: AccessCount;
  unresolved: AccessCount;
};

// One silent source makes the total a lower bound; only silent sources make it unknown.
function total(counts: AccessCount[]): AccessCount {
  const known = counts.filter((count): count is NonNullable<AccessCount> => count !== null);
  if (!known.length) return null;
  return { value: known.reduce((sum, count) => sum + count.value, 0),
    atLeast: known.length < counts.length || known.some((count) => count.atLeast) };
}

export function accessSummary(rows: ConnectorAccess[]): AccessSummary {
  const having = (finding: AccessFinding) => rows.filter((row) => row.findings.includes(finding)).length;
  return {
    sources: rows.length,
    affected: rows.filter((row) => row.findings.length > 0).length,
    counts: { unresolved: having("unresolved"), withheld: having("withheld"), incomplete: having("incomplete"), unreported: having("unreported") },
    withheld: total(rows.map((row) => row.withheld)),
    unresolved: total(rows.map((row) => row.unresolved)),
  };
}

/** The affected sources, most urgent finding first, otherwise in the server's order. */
export function affectedSources(rows: ConnectorAccess[], finding: AccessFinding | null): ConnectorAccess[] {
  const rank = (row: ConnectorAccess) => ACCESS_FINDINGS.indexOf(row.findings[0]);
  return rows.filter((row) => (finding ? row.findings.includes(finding) : row.findings.length > 0))
    .sort((left, right) => rank(left) - rank(right));
}
