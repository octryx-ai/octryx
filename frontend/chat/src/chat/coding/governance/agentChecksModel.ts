// Work › Coding rules › Agent checks: rules in words the PR review bot runs on every matching pull request, each
// reported as its own status check. Every change is a new version; who wrote or changed a version does not approve it.
import type { Locale } from "../../../i18n/index";
import type { StatusTone } from "../../../layout/StatusLabel";
import { lessonsText } from "./lessonsGerman";

export type AgentCheckState = "proposed" | "approved" | "superseded" | "rejected";
export type AgentCheckScope = { repositories?: string[]; paths?: string[] };
export type AgentCheck = {
  id: string;
  team_id?: string;
  key: string;
  version: number;
  name: string;
  rule: string;
  scope: AgentCheckScope;
  severity: "blocking" | "warning";
  state: AgentCheckState;
  enabled: boolean;
  author: { kind?: string; user_id?: string };
  edits: { by: string; at: string; fields: string[]; reason?: string }[];
  decision: { state: string; by: string; at: string; reason: string } | null;
};
export type AgentCheckList = { items: AgentCheck[]; counts: Record<AgentCheckState, number>; may_approve: boolean;
  teams?: { id: string; name: string }[]; team_off?: string[] };
/** A team check seen from one Workspace: whether that Workspace switched it off, and who may change that. */
export type HereSwitch = { workspaceId: string; mayApprove: boolean; off: boolean };
export type AgentCheckDraft = { name: string; rule: string; repositories: string; paths: string; severity: AgentCheck["severity"] };

export const EMPTY_DRAFT: AgentCheckDraft = { name: "", rule: "", repositories: "", paths: "", severity: "warning" };

const list = (text: string) => text.split(/[\n,]/).map((item) => item.trim()).filter(Boolean);

export function draftOf(check: AgentCheck): AgentCheckDraft {
  return { name: check.name, rule: check.rule, repositories: (check.scope.repositories ?? []).join(", "),
    paths: (check.scope.paths ?? []).join(", "), severity: check.severity };
}

export function bodyOf(draft: AgentCheckDraft) {
  return { name: draft.name.trim(), rule: draft.rule.trim(), severity: draft.severity,
    scope: { repositories: list(draft.repositories), paths: list(draft.paths) } };
}

/** The status context the review bot posts the check under. */
export const statusContext = (check: Pick<AgentCheck, "key" | "team_id">) =>
  `octryx/check/${check.team_id ? `team/${check.team_id.slice(0, 8)}/` : ""}${check.key}`;
export const offName = (check: Pick<AgentCheck, "key" | "team_id">) => `${check.team_id}/${check.key}`;

/** "acme/shop · shop/*.py" or "Every repository · every file" */
export function scopeWords(scope: AgentCheckScope, locale: Locale = "en"): string {
  const repositories = scope.repositories?.length ? scope.repositories.join(", ") : lessonsText(locale, "Every repository");
  const paths = scope.paths?.length ? scope.paths.join(", ") : lessonsText(locale, "every file");
  return `${repositories} · ${paths}`;
}

export const severityWords = (check: Pick<AgentCheck, "severity">, locale: Locale = "en") =>
  lessonsText(locale, check.severity === "blocking" ? "Blocking: a failure fails the pull request" : "Warning: reported, never blocks");

export function checkStatus(check: Pick<AgentCheck, "state" | "enabled">, locale: Locale = "en"): { label: string; tone: StatusTone } {
  if (check.state === "approved") {
    return check.enabled ? { label: lessonsText(locale, "In force"), tone: "success" }
      : { label: lessonsText(locale, "Switched off"), tone: "neutral" };
  }
  if (check.state === "proposed") return { label: lessonsText(locale, "Waiting for approval"), tone: "attention" };
  return { label: lessonsText(locale, check.state === "superseded" ? "Superseded" : "Rejected"), tone: "neutral" };
}

/** Why the viewer cannot approve (English; the panel shows it with lessonsText), or "" when the button is theirs. */
export function approveBlocker(check: AgentCheck, viewerId: string, mayApprove: boolean): string {
  if (check.state !== "proposed") return "";
  if (!mayApprove) return "Only this Workspace's approvers approve (by default the Workspace owner; see Work › Coding rules › Lessons and checks › Approvers).";
  if (check.author.user_id === viewerId || check.edits.some((edit) => edit.by === viewerId)) {
    return "You wrote or changed this version, so a second person approves it.";
  }
  return "";
}

/** A convention as a proposed agent check: its text becomes the rule, its repository the scope. */
export function fromConvention(summary: string, repository: string | undefined, workspaceWide: boolean) {
  const rule = summary.trim();
  const name = rule.replace(/^In [^:]{1,80}:\s*/, "").split(/[.;]/)[0].slice(0, 80).trim() || "Team convention";
  const repositories = !workspaceWide && repository && repository !== "*" ? [repository] : [];
  return { name, rule, severity: "warning" as const, scope: { repositories, paths: [] } };
}

/** Where a set of checks lives: a Workspace's own, or a team's (run in every Workspace linked to the team). */
export const workspaceChecks = (workspaceId: string) => `/api/v1/workspaces/${encodeURIComponent(workspaceId)}/agent-checks`;
export const teamChecks = (teamId: string) => `/api/v1/teams/${encodeURIComponent(teamId)}/agent-checks`;

async function request<T>(url: string, init?: RequestInit): Promise<T> {
  const response = await fetch(url, { credentials: "same-origin", headers: { "Content-Type": "application/json" }, ...init });
  const payload = await response.json().catch(() => null) as ({ detail?: { code?: string; message?: string } } & T) | null;
  if (!response.ok) {
    const error = new Error(payload?.detail?.message ?? "The request failed. Try again.") as Error & { code?: string };
    error.code = payload?.detail?.code;
    throw error;
  }
  return payload as T;
}

const post = <T,>(url: string, body: unknown) => request<T>(url, { method: "POST", body: JSON.stringify(body) });
const one = (base: string, id: string, action: string) => `${base}/${encodeURIComponent(id)}/${action}`;

export const loadAgentChecks = (base: string) => request<AgentCheckList>(base);
export const loadVersions = (base: string, id: string) =>
  request<{ items: AgentCheck[] }>(one(base, id, "versions")).then((answer) => answer.items);
export const createAgentCheck = (base: string, body: unknown) => post<AgentCheck>(base, body);
export const changeAgentCheck = (base: string, id: string, body: unknown) => post<AgentCheck>(one(base, id, "change"), body);
export const approveAgentCheck = (base: string, id: string) => post<AgentCheck>(one(base, id, "approve"), {});
export const rejectAgentCheck = (base: string, id: string, reason: string) => post<AgentCheck>(one(base, id, "reject"), { reason });
export const switchAgentCheck = (base: string, id: string, enabled: boolean, reason: string) =>
  post<AgentCheck>(one(base, id, "enabled"), { enabled, reason });
export const switchHere = (workspaceId: string, id: string, enabled: boolean, reason: string) =>
  post<AgentCheck>(`${workspaceChecks(workspaceId)}/team/${encodeURIComponent(id)}/here`, { enabled, reason });
