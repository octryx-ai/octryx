// Decided by the server's approval view, never by the action string or the reason text.

import type { ApprovalSummary } from "../../chatDecisionTypes";
import { text, type Locale } from "../../i18n/index";

export type ApprovalCardActionKind = "reject" | "retry" | "approve" | "always";
export type ApprovalDecisionKind = "approve" | "reject" | "always";

export type ApprovalCardAction = {
  kind: ApprovalCardActionKind;
  label: string;
};

export type ApprovalCardModel = {
  actions: ApprovalCardAction[];
  statusLabel: string | null;
};

export function formatApprovalStatus(value: string | null | undefined, locale: Locale = "en") {
  const normalized = String(value || "pending")
    .trim()
    .toLowerCase();
  if (normalized === "approved") {
    return text(locale, "Approved", "Genehmigt");
  }
  if (normalized === "rejected") {
    return text(locale, "Denied", "Abgelehnt");
  }
  if (normalized === "expired") {
    return text(locale, "Timed out", "Abgelaufen");
  }
  return text(locale, "Pending", "Ausstehend");
}

export function standingRuleScopeLabel(
  rule: ApprovalSummary["standingRule"],
): string | null {
  if (!rule || typeof rule.toolName !== "string" || !rule.toolName) {
    return null;
  }
  return rule.argumentClass ? `${rule.toolName} · ${rule.argumentClass}` : rule.toolName;
}

export type OfferedDecision = "once" | "always" | "deny";
const OFFERED: ReadonlySet<string> = new Set(["once", "always", "deny"]);

export function offeredDecisions(preview: unknown): OfferedDecision[] | null {
  const raw = preview && typeof preview === "object" ? (preview as { offered_decisions?: unknown }).offered_decisions : null;
  if (!Array.isArray(raw) || !raw.length) return null;
  return raw.map((item) => String(item)).filter((item): item is OfferedDecision => OFFERED.has(item));
}

export function alwaysOffered(approval: Pick<ApprovalSummary, "changePreview">): boolean {
  return offeredDecisions(approval.changePreview?.preview)?.includes("always") ?? false;
}

export const APPROVAL_ALREADY_RESOLVED = "approval_already_resolved";
export const ALREADY_DECIDED_TEXT = "This approval was already decided.";

// Another 409 on "always" means no standing rule is allowed; any other 409 is an expired gate.
export function approvalDecisionErrorText(
  decision: ApprovalDecisionKind,
  status: number | null,
  message = "",
  code: string | null = null,
  locale: Locale = "en",
): string {
  if (code === APPROVAL_ALREADY_RESOLVED) return text(locale, ALREADY_DECIDED_TEXT, "Über diese Freigabe wurde bereits entschieden.");
  if (status === 409 && decision === "always") {
    return text(locale, "This request cannot be allowed for the whole Workspace. Allow it once or deny it.",
      "Diese Anfrage kann nicht für den ganzen Arbeitsbereich erlaubt werden. Erlaube sie einmal oder lehne sie ab.");
  }
  if (status === 409) return text(locale, "This approval is no longer waiting: its time ran out.", "Diese Freigabe wartet nicht mehr: Ihre Zeit ist abgelaufen.");
  if (status === 403) return text(locale, "You may not decide this approval.", "Du darfst über diese Freigabe nicht entscheiden.");
  if (status === 404) {
    return text(locale, "This approval no longer exists or is not visible to you.", "Diese Freigabe existiert nicht mehr oder ist für dich nicht sichtbar.");
  }
  return message
    ? text(locale, `The decision did not go through: ${message}`, `Die Entscheidung wurde nicht übernommen: ${message}`)
    : text(locale, "The decision did not go through.", "Die Entscheidung wurde nicht übernommen.");
}

export function approvalCardModel(
  approval: Pick<ApprovalSummary, "status" | "standingRule" | "changePreview">,
  {
    canRetry,
    canGrantStandingConfirmation = false,
  }: { canRetry: boolean; canGrantStandingConfirmation?: boolean },
  locale: Locale = "en",
): ApprovalCardModel {
  const pending =
    String(approval.status || "pending")
      .trim()
      .toLowerCase() === "pending";
  const retry: ApprovalCardAction[] = canRetry
    ? [{ kind: "retry", label: text(locale, "Retry from here", "Ab hier wiederholen") }]
    : [];
  const always: ApprovalCardAction[] =
    canGrantStandingConfirmation && alwaysOffered(approval)
      ? [{ kind: "always", label: text(locale, "Always for this Workspace", "Immer in diesem Arbeitsbereich") }]
      : [];
  const actions: ApprovalCardAction[] = pending
    ? [
        { kind: "reject", label: text(locale, "Deny", "Ablehnen") },
        ...retry,
        ...always,
        { kind: "approve", label: text(locale, "Allow once", "Einmal erlauben") },
      ]
    : retry;
  return {
    actions,
    statusLabel: actions.length ? null : formatApprovalStatus(approval.status, locale),
  };
}
