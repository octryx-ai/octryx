// The run history lines from its events: phases, review rounds, decisions (person or platform) and the end.
import {
  ALLOWED_BY_DEFAULT_EVENT, TOOL_DENIED_EVENT, allowedByDefaultLine, sameAllowedByDefault, toolDeniedLine,
} from "./allowedByDefaultModel";
import type { Remedy } from "../devices/remedyModel";
import { documentationLine, type RunHistoryLink } from "./documentationEventsModel";
import type { StatusTone } from "../../layout/StatusLabel";
import { WORKFLOW_RUNS_PATH } from "../../features/workflowRun/workflowRunRequests";
import { type RunNode } from "../../features/workflowRun/workflowRunTypes";

// ---- How this run went (run card mock) ----------------------------------------------------------
// The run's history from its events: where it went on by itself (auto-accepted, auto-revised) is a quiet grey label
// with the reason, never a decision card, so the person sees where they were not asked and why.

export type RunEvent = {
  id: string;
  kind: string;
  node_id: string | null;
  detail: Record<string, unknown> | null;
  actor_id: string | null;
  created_at: string | null;
};
// A person's decision on the run (events endpoint `decisions`); `approval_id` when an approval carried it.
export type RunDecision = {
  id: string;
  node_id: string | null;
  action: string;
  approval_id: string | null;
  decided_by: string | null;
};
export type RunAutoLabel = "Auto-accepted" | "Auto-revised" | "Open findings" | "Needs a look";
export type RunHistoryEntry = {
  id: string;
  time: string;
  title: string;
  auto: RunAutoLabel | null;
  text: string;
  // The label's tone: neutral for the platform's routine steps, attention where a person still has to decide.
  tone?: StatusTone;
  // A secondary line under the text (the platform's own reason).
  note?: string;
  // The run went on with open review findings here: the run card lists them after the history.
  findings?: boolean;
  // The approval this decision was taken on: the line links to its detail page.
  approvalId?: string;
  // A documentation event's page (external) or the Documentation target card to fix a skip.
  link?: RunHistoryLink;
  // A routine line in muted text (a tool call only a Workspace default allowed).
  quiet?: boolean;
  // A refused tool call's one-click fix ("Allow in this Workspace").
  remedy?: Remedy;
};

/** "Continued with 3 open findings (1 high) — decide on the PR" (on_open_high: continue_with_findings). */
export function openFindingsEventText(detail: Record<string, unknown> | null | undefined): string {
  const findings = Math.max(0, Number(detail?.findings) || 0);
  const high = Math.max(0, Number(detail?.high) || 0);
  const count = `${findings} open finding${findings === 1 ? "" : "s"}`;
  return `Continued with ${count}${high ? ` (${high} high)` : ""} — decide on the PR`;
}

export function runEventsPath(runId: string): string {
  return `${WORKFLOW_RUNS_PATH}/${encodeURIComponent(runId)}/events`;
}

/** "09:24" in the viewer's time zone; "" without a time. */
export function clockTime(iso: string | null | undefined): string {
  if (!iso) return "";
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return "";
  return `${String(date.getHours()).padStart(2, "0")}:${String(date.getMinutes()).padStart(2, "0")}`;
}

function sentence(text: unknown): string {
  const value = String(text ?? "").trim();
  return value ? value[0].toUpperCase() + value.slice(1) : "";
}

const DECIDED: Record<string, string> = {
  confirmed: "confirmed",
  changed: "answered, another round",
  stopped: "stopped",
  approved: "approved",
  rejected: "rejected",
};

const ENDED: Record<string, string> = {
  completed: "Run finished",
  stopped: "Run stopped",
  failed: "Run failed",
  paused: "Run paused",
};

type EventDetail = Record<string, unknown>;
// What one event adds to the history; the entry's id and time come from the event itself.
type HistoryLine = Omit<RunHistoryEntry, "id" | "time" | "auto"> & { auto?: RunAutoLabel };
type HistoryContext = {
  titleOf: (nodeId: string | null, fallback: string) => string;
  approvalOf: (event: RunEvent, action: string) => string | undefined;
  nextRound: () => number;
  projectId: string | null;
};

function historyContext(nodes: RunNode[] | null | undefined, decisions: RunDecision[] | null | undefined,
  projectId: string | null): HistoryContext {
  const titles = new Map((nodes ?? []).map((node) => [node.id, node.title || node.id]));
  // A decision event and its decision record are written together (same node, action and person), in order.
  const unmatched = [...(decisions ?? [])];
  let rounds = 0;
  return {
    projectId,
    titleOf: (nodeId, fallback) => (nodeId && titles.get(nodeId)) || fallback,
    approvalOf: (event, action) => {
      const index = unmatched.findIndex((decision) => decision.node_id === event.node_id && decision.action === action
        && decision.decided_by === event.actor_id);
      if (index < 0) return undefined;
      const [decision] = unmatched.splice(index, 1);
      return decision.approval_id || undefined;
    },
    nextRound: () => {
      rounds += 1;
      return rounds;
    },
  };
}

/** Where the run went on without asking a person. */
function platformDecisionLine(kind: string, detail: EventDetail, title: string): HistoryLine | null {
  if (kind === "auto_accepted") {
    return { title, auto: "Auto-accepted", text: sentence(detail.reason) || "Everything the platform checks passed" };
  }
  if (kind === "accepted_with_open_findings") {
    return {
      title,
      auto: "Open findings",
      tone: "attention",
      text: openFindingsEventText(detail),
      note: sentence(detail.reason),
      findings: true,
    };
  }
  if (kind === "auto_revised") {
    const revision = Number(detail.revision) || null;
    return {
      title,
      auto: "Auto-revised",
      text: `${revision ? `Revision ${revision}: the` : "The"} agent fixes the review's findings on its own`,
    };
  }
  return null;
}

function reviewVerdictLine(detail: EventDetail, round: number): HistoryLine {
  const findings = Number(detail.findings) || 0;
  const verdict = detail.verdict === "pass" ? "ready to ship"
    : detail.verdict === "changes" ? "changes needed" : String(detail.verdict ?? "no verdict");
  return {
    title: `Review round ${round}`,
    text: `${verdict}${findings ? ` · ${findings} finding${findings === 1 ? "" : "s"}` : ""}`,
  };
}

/** A person's decision, a started phase, the start and the end of the run. */
function progressLine(event: RunEvent, detail: EventDetail, { titleOf, approvalOf }: HistoryContext): HistoryLine | null {
  if (event.kind === "decision" && event.actor_id && detail.action) {
    // The platform's own decisions (no actor) are shown by their auto_accepted / accepted_with_open_findings /
    // auto_revised event.
    const action = String(detail.action);
    const approvalId = approvalOf(event, action);
    return { title: titleOf(event.node_id, "Decision"), text: DECIDED[action] ?? action, ...(approvalId ? { approvalId } : {}) };
  }
  if (event.kind === "node_entered" && detail.kind === "phase") {
    const round = Number(detail.iteration) || 0;
    return { title: titleOf(event.node_id, "Phase"), text: round > 1 ? `started, round ${round}` : "started" };
  }
  if (event.kind === "run_started") return { title: "Run", text: "started" };
  if (ENDED[event.kind]) {
    return { title: ENDED[event.kind], text: event.kind === "completed" && detail.outcome ? String(detail.outcome) : "" };
  }
  return null;
}

function historyLine(event: RunEvent, detail: EventDetail, context: HistoryContext): HistoryLine | null {
  if (event.kind === TOOL_DENIED_EVENT) return toolDeniedLine(detail);
  const documentation = documentationLine(event.kind, detail, context.projectId);
  if (documentation) {
    const { link, ...line } = documentation;
    return { ...line, ...(link ? { link } : {}) };
  }
  if (event.kind === "review_verdict") return reviewVerdictLine(detail, context.nextRound());
  return platformDecisionLine(event.kind, detail, context.titleOf(event.node_id, "Decision"))
    ?? progressLine(event, detail, context);
}

/** The run's history, oldest first: phases started, review rounds, decisions (a person's or the platform's), the end. */
export function runHistory(
  events: RunEvent[] | null | undefined,
  nodes: RunNode[] | null | undefined,
  formatTime: (iso: string | null | undefined) => string = clockTime,
  decisions: RunDecision[] | null | undefined = null,
  projectId: string | null = null,
): RunHistoryEntry[] {
  const context = historyContext(nodes, decisions, projectId);
  const entries: RunHistoryEntry[] = [];
  // The open "Allowed by default" row: equal calls in a row fold into it ("· 3 times").
  let allowed: { detail: EventDetail; times: number; index: number } | null = null;
  for (const event of events ?? []) {
    const detail = event.detail ?? {};
    const base = { id: event.id, time: formatTime(event.created_at), auto: null };
    if (event.kind === ALLOWED_BY_DEFAULT_EVENT) {
      if (allowed && allowed.index === entries.length - 1 && sameAllowedByDefault(allowed.detail, detail)) {
        allowed.times += 1;
        entries[allowed.index] = { ...entries[allowed.index], ...allowedByDefaultLine(detail, allowed.times) };
      } else {
        allowed = { detail, times: 1, index: entries.length };
        entries.push({ ...base, ...allowedByDefaultLine(detail) });
      }
      continue;
    }
    const line = historyLine(event, detail, context);
    if (line) entries.push({ ...base, ...line });
  }
  return entries;
}

/** How often the platform sent the work back on its own before the person was asked ("" for none). */
export function autoRevisedText(events: RunEvent[] | null | undefined): string {
  const count = (events ?? []).filter((event) => event.kind === "auto_revised").length;
  if (!count) return "";
  return `The agent revised ${count === 1 ? "once" : `${count} times`} on its own before you were asked`;
}
