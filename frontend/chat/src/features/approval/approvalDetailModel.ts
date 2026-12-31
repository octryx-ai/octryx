import { text as t, type Locale } from "../../i18n/index";
import type { StatusTone } from "../../layout/StatusLabel";
import { connectorWriteView } from "./connectorWriteView";
import { restRequestView } from "./restRequestView";
import { writePlanNote, writePlanView } from "./writePlanView";
import { offeredDecisions, type ApprovalDecisionKind } from "./approvalCardActions";

export type ApprovalDetail = {
  id: string;
  kind: "session" | "task_run" | "governance" | string;
  status: string;
  action: string;
  sessionId: string | null;
  taskRunId: string | null;
  workflowRunId: string | null;
  workspaceId: string | null;
  requestedBy: string | null;
  requestedByName: string | null;
  approvedBy: string | null;
  approvedByName: string | null;
  decisionNote: string | null;
  createdAt: string | null;
  resolvedAt: string | null;
  payload: Record<string, unknown> | null;
  title: string | null;
  subtitle: string | null;
  details: string[] | null;
  offered: Array<"once" | "always" | "deny">;
};

const record = (value: unknown): Record<string, unknown> | null =>
  value && typeof value === "object" && !Array.isArray(value) ? (value as Record<string, unknown>) : null;
const text = (value: unknown): string | null => (typeof value === "string" && value.trim() ? value : null);

export function parseApprovalDetail(payload: unknown): ApprovalDetail | null {
  const raw = record(payload);
  const id = text(raw?.id);
  const status = text(raw?.status);
  if (!raw || !id || !status) return null;
  const preview = record(raw.payload);
  return {
    id,
    kind: text(raw.kind) ?? "session",
    status: status.toLowerCase(),
    action: text(raw.action) ?? "",
    sessionId: text(raw.session_id),
    taskRunId: text(raw.task_run_id),
    workflowRunId: text(raw.workflow_run_id),
    workspaceId: text(raw.workspace_id),
    requestedBy: text(raw.requested_by),
    requestedByName: text(raw.requested_by_name),
    approvedBy: text(raw.approved_by),
    approvedByName: text(raw.approved_by_name),
    decisionNote: text(raw.decision_note),
    createdAt: text(raw.created_at),
    title: text(raw.title),
    subtitle: text(raw.subtitle),
    details: Array.isArray(raw.details) ? raw.details.map(String).filter(Boolean) : null,
    resolvedAt: text(raw.resolved_at),
    payload: preview,
    offered: offeredDecisions({ offered_decisions: raw.offered_decisions }) ?? [],
  };
}

export type ApprovalDetailState =
  | { kind: "loading" }
  | { kind: "message"; text: string; retry?: boolean }
  | { kind: "ready"; detail: ApprovalDetail };

export type ApprovalAnswer = { status: number; payload?: unknown };

export function approvalDetailState(answer: ApprovalAnswer | null, locale: Locale = "en"): ApprovalDetailState {
  const message = (english: string, german: string, retry?: boolean): ApprovalDetailState =>
    ({ kind: "message", text: t(locale, english, german), ...(retry ? { retry } : {}) });
  if (!answer) return { kind: "loading" };
  const { status } = answer;
  if (status === 404) {
    return message("This approval does not exist or is not visible to you.", "Diese Freigabe existiert nicht oder ist für dich nicht sichtbar.");
  }
  if (status === 401 || status === 403) return message("You may not see this approval.", "Du darfst diese Freigabe nicht sehen.");
  if (status === 0) {
    return message("The approval could not be loaded. Check the connection and reload.",
      "Die Freigabe konnte nicht geladen werden. Prüfe die Verbindung und lade die Seite neu.", true);
  }
  if (status < 200 || status >= 300) {
    return message(`The approval could not be loaded (HTTP ${status}).`, `Die Freigabe konnte nicht geladen werden (HTTP ${status}).`, true);
  }
  const detail = parseApprovalDetail(answer.payload);
  return detail ? { kind: "ready", detail } : message("The approval could not be read.", "Die Freigabe konnte nicht gelesen werden.");
}

export function approvalIdFromSearch(search: string): string | null {
  const id = new URLSearchParams(search).get("approval") ?? "";
  return /^[A-Za-z0-9_-]{1,64}$/.test(id) ? id : null;
}

export const approvalDetailHref = (approvalId: string) =>
  `/chat?area=operations&tab=approvalDetail&approval=${encodeURIComponent(approvalId)}`;

export type ApprovalDetailStatus = { label: string; tone: StatusTone };

export function approvalDetailStatus(status: string, locale: Locale = "en"): ApprovalDetailStatus {
  if (status === "approved") return { label: t(locale, "Approved", "Genehmigt"), tone: "neutral" };
  if (status === "rejected" || status === "denied") return { label: t(locale, "Denied", "Abgelehnt"), tone: "problem" };
  if (status === "expired") return { label: t(locale, "Timed out", "Abgelaufen"), tone: "neutral" };
  return { label: t(locale, "Waiting for a decision", "Wartet auf eine Entscheidung"), tone: "attention" };
}

export type ApprovalPreviewKind = "plan" | "rest" | "connector" | "generic" | "none";

export function approvalPreviewKind(payload: Record<string, unknown> | null): ApprovalPreviewKind {
  if (!payload) return "none";
  if (writePlanView(payload)) return "plan";
  if (restRequestView(payload)) return "rest";
  const toolName = typeof payload.toolName === "string" ? payload.toolName : null;
  if (connectorWriteView(payload, toolName)) return "connector";
  return "generic";
}

export type ApprovalTexts = { title: string; subtitle: string };

/** A REST write keeps its own title: it names the request, which the server's sentence does not. */
export function approvalTexts(
  served: { title?: unknown; subtitle?: unknown } | null,
  payload: Record<string, unknown> | null,
  locale: Locale = "en",
): ApprovalTexts {
  const subtitle = text(served?.subtitle) ?? "";
  const rest = restRequestView(payload, locale);
  return { title: rest ? rest.title : text(served?.title) ?? t(locale, "Approval", "Freigabe"), subtitle };
}

export type ApprovalDetailAction = { kind: ApprovalDecisionKind; label: string };

/** A governance publication is decided on its publishing page, so it gets no buttons here. */
export function approvalDetailActions(
  detail: Pick<ApprovalDetail, "status" | "kind" | "offered">,
  preview: ApprovalPreviewKind = "generic",
  locale: Locale = "en",
): ApprovalDetailAction[] {
  if (detail.status !== "pending" || detail.kind === "governance") return [];
  const { offered } = detail;
  const write = preview === "plan" || preview === "connector";
  const actions: ApprovalDetailAction[] = [];
  if (offered.includes("deny")) actions.push({ kind: "reject", label: t(locale, write ? "Reject" : "Deny", "Ablehnen") });
  if (offered.includes("always") && detail.kind === "session") {
    actions.push({ kind: "always", label: t(locale, "Always for this Workspace", "Immer in diesem Arbeitsbereich") });
  }
  if (offered.includes("once")) {
    actions.push({ kind: "approve", label: write ? t(locale, "Approve", "Genehmigen") : t(locale, "Allow once", "Einmal erlauben") });
  }
  return actions;
}

export function approvalDetailNote(actions: ApprovalDetailAction[], preview: ApprovalPreviewKind, locale: Locale = "en"): string {
  if (preview === "plan") return writePlanNote(locale);
  return actions.some((action) => action.kind === "always")
    ? t(locale, "Allow once, or for every same request in this Workspace.", "Einmal erlauben oder für jede gleiche Anfrage in diesem Arbeitsbereich.")
    : t(locale, "Only this request. The next one asks again.", "Nur diese Anfrage. Bei der nächsten wird erneut gefragt.");
}

/** Where a decision is sent: a chat approval through the chat's own route (it resumes the turn), else the API. */
export function approvalDecisionRequest(
  detail: Pick<ApprovalDetail, "id" | "kind">,
  decision: ApprovalDecisionKind,
): { url: string; body?: string } {
  const id = encodeURIComponent(detail.id);
  if (detail.kind === "session") return { url: `/chat/api/approvals/${id}/${decision}` };
  return { url: `/api/v1/approvals/${id}/${decision}`, body: JSON.stringify({}) };
}

export type ApprovalDetailLink = { label: string; text: string; href: string };

export function approvalDetailLinks(
  detail: Pick<ApprovalDetail, "sessionId" | "workflowRunId">,
  locale: Locale = "en",
): ApprovalDetailLink[] {
  if (!detail.sessionId) return [];
  const href = `/chat?session_id=${encodeURIComponent(detail.sessionId)}`;
  return detail.workflowRunId
    ? [{ label: t(locale, "Workflow run", "Workflow-Lauf"), text: t(locale, "Open the run ›", "Lauf öffnen ›"), href }]
    : [{ label: "Chat", text: t(locale, "Open the chat ›", "Chat öffnen ›"), href }];
}

export function personText(name: string | null, id: string | null, locale: Locale = "en"): string {
  return name ?? (id ? `${t(locale, "user", "Konto")} ${id.slice(0, 8)}` : t(locale, "unknown", "unbekannt"));
}
