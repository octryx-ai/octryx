import { connectorWriteStatus, connectorWriteView, type ConnectorWriteView } from "../features/approval/connectorWriteView";
import { writePlanResult, writePlanView, type WritePlanDecider, type WritePlanView } from "../features/approval/writePlanView";

export type PendingWrite = { id: string; status: string; view: ConnectorWriteView };

export type PendingPlan = {
  id: string;
  status: string;
  decided: boolean;
  view: WritePlanView;
  decider: WritePlanDecider;
};

const record = (value: unknown) =>
  value && typeof value === "object" && !Array.isArray(value)
    ? (value as Record<string, unknown>)
    : null;

/** The chat's connector writes that wait for the person (other approvals are not answered on the phone). */
export function pendingWrites(approvals: unknown): PendingWrite[] {
  return (Array.isArray(approvals) ? approvals : []).flatMap((raw) => {
    const approval = record(raw);
    const change = record(approval?.changePreview);
    const view = connectorWriteView(record(change?.preview), typeof change?.toolName === "string" ? change.toolName : null);
    const status = String(approval?.status ?? "pending");
    if (!approval || typeof approval.id !== "string" || !view || connectorWriteStatus(status).tone !== "attention") return [];
    // The server's title for it, else the preview's own.
    const title = typeof approval.title === "string" && approval.title.trim() ? approval.title : view.title;
    return [{ id: approval.id, status, view: { ...view, title } }];
  });
}

/** The chat's write plans that wait for the person, plus the ones decided on this page (shown as their result line). */
export function pendingWritePlans(
  approvals: unknown,
  decidedHere: ReadonlySet<string> = new Set(),
  currentUserId: string | null = null,
): PendingPlan[] {
  return (Array.isArray(approvals) ? approvals : []).flatMap((raw) => {
    const approval = record(raw);
    const view = writePlanView(
      record(record(approval?.changePreview)?.preview),
    );
    const status = String(approval?.status ?? "pending").toLowerCase();
    if (!approval || typeof approval.id !== "string" || !view) return [];
    const decided = Boolean(writePlanResult(status, view));
    const decider: WritePlanDecider = {
      approvedBy:
        typeof approval.approvedBy === "string" ? approval.approvedBy : null,
      approvedByName:
        typeof approval.approvedByName === "string"
          ? approval.approvedByName
          : null,
      currentUserId,
    };
    return !decided || decidedHere.has(approval.id)
      ? [{ id: approval.id, status, decided, view, decider }]
      : [];
  });
}
